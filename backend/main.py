import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from bson import ObjectId

from backend.pdf_utils import extract_text_from_pdf, chunk_text, extract_text
from backend.vector_store import (
    add_documents_to_store,
    add_documents_to_store_for_file,
    search_documents,
    is_store_empty,
    delete_store_namespace,
    index,
    get_all_chunks,
)
from backend.llm import query_groq_with_context
from backend.database import init_db, chats_collection
from backend.auth import router as auth_router, get_current_user


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize DB indexes on startup
    await init_db()
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

TEMP_DIR = os.path.join(os.path.dirname(__file__), "temp")

# Include the authentication router
app.include_router(auth_router)


# Pydantic Schemas
class QueryRequest(BaseModel):
    question: str
    chat_id: str


class DeleteRequest(BaseModel):
    chat_id: str

class DeleteFileRequest(BaseModel):
    chat_id: str
    filename: str


class ChatCreateRequest(BaseModel):
    id: str
    name: str


class ChatUpdateRequest(BaseModel):
    name: str
    messages: list
    uploaded_file: str = None
    status: str = ""


# Chat CRUD Routes (Persisted in MongoDB Atlas)
@app.get("/chats")
async def get_chats(current_user: dict = Depends(get_current_user)):
    """Retrieve all chats belonging to the authenticated user."""
    user_id = ObjectId(current_user["id"])
    cursor = chats_collection.find({"user_id": user_id}).sort("updated_at", -1)
    chats = []
    async for doc in cursor:
        uploaded_files = doc.get("uploaded_files", [])
        if not uploaded_files and doc.get("uploaded_file"):
            uploaded_files = [doc["uploaded_file"]]
        chats.append({
            "id": doc["_id"],
            "name": doc["name"],
            "messages": doc.get("messages", []),
            "uploadedFiles": uploaded_files,
            "uploadedFile": uploaded_files[0] if uploaded_files else None,
            "status": doc.get("status", "")
        })
    return chats


@app.post("/chats")
async def create_chat(request: ChatCreateRequest, current_user: dict = Depends(get_current_user)):
    """Create a new chat session in the database."""
    user_id = ObjectId(current_user["id"])
    
    # Check if chat already exists
    existing = await chats_collection.find_one({"_id": request.id})
    if existing:
        if str(existing["user_id"]) != current_user["id"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chat ID already in use.")
        return {"status": "success", "detail": "Chat already exists."}

    new_chat = {
        "_id": request.id,
        "user_id": user_id,
        "name": request.name,
        "messages": [],
        "uploaded_file": None,
        "status": "",
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc)
    }
    await chats_collection.insert_one(new_chat)
    return {"status": "success", "chat_id": request.id}


@app.put("/chats/{chat_id}")
async def update_chat(chat_id: str, request: ChatUpdateRequest, current_user: dict = Depends(get_current_user)):
    """Update an existing chat session (rename or save messages)."""
    user_id = ObjectId(current_user["id"])
    
    # Check ownership
    chat = await chats_collection.find_one({"_id": chat_id, "user_id": user_id})
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found or unauthorized.")

    update_data = {
        "name": request.name,
        "messages": request.messages,
        "status": request.status,
        "updated_at": datetime.now(timezone.utc)
    }
    if request.uploaded_file is not None:
        update_data["uploaded_file"] = request.uploaded_file

    await chats_collection.update_one({"_id": chat_id}, {"$set": update_data})
    return {"status": "success"}


# Secured Chatbot Vector Endpoints
@app.post("/upload-files")
async def upload_files(
    chat_id: str,
    files: list[UploadFile] = File(...),
    current_user: dict = Depends(get_current_user)
):
    # Verify ownership of the chat
    user_id = ObjectId(current_user["id"])
    chat = await chats_collection.find_one({"_id": chat_id, "user_id": user_id})
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found or unauthorized.")

    os.makedirs(TEMP_DIR, exist_ok=True)
    
    # Get currently uploaded files
    uploaded_files = chat.get("uploaded_files", [])
    if not uploaded_files and chat.get("uploaded_file"):
        uploaded_files = [chat["uploaded_file"]]
    
    new_filenames = []
    total_chunks = 0
    
    for file in files:
        filename = file.filename
        ext = os.path.splitext(filename.lower())[1]
        
        # Check if file already exists in this chat session to prevent duplicate ingest
        if filename in uploaded_files:
            continue
            
        temp_path = os.path.join(TEMP_DIR, f"{uuid.uuid4().hex}{ext}")
        try:
            # Save file temporarily
            with open(temp_path, "wb") as f:
                f.write(await file.read())
            
            # Extract text using general helper
            text = extract_text(temp_path, filename)
            chunks = chunk_text(text)
            
            if not chunks:
                continue # Skip empty files
                
            docs = [
                {"id": str(uuid.uuid4()), "text": chunk, "metadata": {"source": filename}}
                for chunk in chunks
            ]
            
            # Ingest docs to Pinecone for this file
            add_documents_to_store_for_file(docs, namespace=chat_id, filename=filename)
            new_filenames.append(filename)
            total_chunks += len(chunks)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            print(f"Error processing file {filename}: {e}")
            raise HTTPException(status_code=500, detail=f"Error processing {filename}: {str(e)}")
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
                
    if not new_filenames:
        return {"status": "success", "detail": "No new files were uploaded."}
        
    # Update DB
    updated_list = list(set(uploaded_files + new_filenames))
    upload_messages = [
        {
            "role": "user",
            "content": f"Uploaded document: {filename}",
            "is_file": True,
            "filename": filename,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        for filename in new_filenames
    ]
    
    await chats_collection.update_one(
        {"_id": chat_id},
        {
            "$set": {
                "uploaded_files": updated_list,
                "uploaded_file": updated_list[0] if updated_list else None,
                "status": "Uploaded",
                "updated_at": datetime.now(timezone.utc)
            },
            "$push": {
                "messages": {"$each": upload_messages}
            }
        }
    )
    
    return {"status": "success", "uploaded": new_filenames, "chunks": total_chunks, "messages": upload_messages}


@app.post("/upload-pdf")
async def upload_pdf(chat_id: str, file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    # Verify ownership of the chat
    user_id = ObjectId(current_user["id"])
    chat = await chats_collection.find_one({"_id": chat_id, "user_id": user_id})
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found or unauthorized.")

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Upload a PDF file.")

    os.makedirs(TEMP_DIR, exist_ok=True)
    temp_path = os.path.join(TEMP_DIR, f"{uuid.uuid4().hex}.pdf")

    try:
        # Save incoming file temporarily to extract text
        with open(temp_path, "wb") as f:
            f.write(await file.read())

        text = extract_text_from_pdf(temp_path)
        chunks = chunk_text(text)

        if not chunks:
            raise HTTPException(status_code=400, detail="The uploaded PDF contains no extractable text.")

        # Create structured document formats
        docs = [
            {"id": str(uuid.uuid4()), "text": chunk, "metadata": {"source": file.filename}}
            for chunk in chunks
        ]

        # Ingest documents into our Pinecone vector store under the specific chat namespace
        add_documents_to_store(docs, namespace=chat_id)
        
        # Update MongoDB with file info
        await chats_collection.update_one(
            {"_id": chat_id},
            {"$set": {"uploaded_file": file.filename, "status": "Uploaded", "updated_at": datetime.now(timezone.utc)}}
        )
        
        return {"status": "success", "chunks": len(chunks)}
    finally:
        # Clean up the raw temp PDF file
        if os.path.exists(temp_path):
            os.remove(temp_path)


@app.post("/query")
async def query(request: QueryRequest, current_user: dict = Depends(get_current_user)):
    user_id = ObjectId(current_user["id"])
    
    # Check ownership
    chat = await chats_collection.find_one({"_id": request.chat_id, "user_id": user_id})
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found or unauthorized.")

    # Check if vectors are present in this specific chat namespace
    if is_store_empty(request.chat_id):
        raise HTTPException(status_code=400, detail="Please upload a PDF file first.")

    # Retrieve matching chunks in the corresponding chat namespace
    matched_docs = search_documents(request.question, namespace=request.chat_id, top_k=4)
    
    context = ""
    if matched_docs:
        context = "\n\n---\n\n".join([doc["text"] for doc in matched_docs])

    answer = query_groq_with_context(request.question, context)
    
    # Sync messages with MongoDB Atlas
    user_msg = {"role": "user", "content": request.question}
    assistant_msg = {"role": "assistant", "content": answer, "matches": matched_docs}
    
    # Update chat name if it was a default placeholder
    chat_name = chat["name"]
    if chat_name == "New Chat":
        chat_name = request.question[:24] + ("..." if len(request.question) > 24 else "")

    await chats_collection.update_one(
        {"_id": request.chat_id},
        {
            "$set": {"name": chat_name, "status": "Ready", "updated_at": datetime.now(timezone.utc)},
            "$push": {"messages": {"$each": [user_msg, assistant_msg]}}
        }
    )

    return {"answer": answer, "matches": matched_docs}


@app.post("/delete-file")
async def delete_file(request: DeleteFileRequest, current_user: dict = Depends(get_current_user)):
    user_id = ObjectId(current_user["id"])
    
    # Check ownership
    chat = await chats_collection.find_one({"_id": request.chat_id, "user_id": user_id})
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found or unauthorized.")

    # Delete chunks for this specific file in Pinecone
    try:
        index.delete(filter={"source": request.filename}, namespace=request.chat_id)
    except Exception as e:
        print(f"Error deleting file from Pinecone: {e}")
    
    # Update database list
    uploaded_files = chat.get("uploaded_files", [])
    if not uploaded_files and chat.get("uploaded_file"):
        uploaded_files = [chat["uploaded_file"]]
        
    updated_list = [f for f in uploaded_files if f != request.filename]
    
    await chats_collection.update_one(
        {"_id": request.chat_id},
        {
            "$set": {
                "uploaded_files": updated_list,
                "uploaded_file": updated_list[0] if updated_list else None,
                "status": "File deleted" if updated_list else "All files deleted",
                "updated_at": datetime.now(timezone.utc)
            },
            "$pull": {
                "messages": {"filename": request.filename}
            }
        }
    )

    return {"status": "success", "detail": f"File '{request.filename}' deleted from chat namespace: {request.chat_id}"}


@app.post("/delete-chat")
async def delete_chat(request: DeleteRequest, current_user: dict = Depends(get_current_user)):
    user_id = ObjectId(current_user["id"])
    
    # Check ownership
    chat = await chats_collection.find_one({"_id": request.chat_id, "user_id": user_id})
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found or unauthorized.")

    # Clean up the entire namespace in Pinecone when a chat is deleted
    delete_store_namespace(request.chat_id)
    
    # Delete from MongoDB
    await chats_collection.delete_one({"_id": request.chat_id})
    
    return {"status": "success", "detail": f"Chat namespace deleted: {request.chat_id}"}


@app.get("/active-files")
async def get_active_files(current_user: dict = Depends(get_current_user)):
    """Scan active files belonging only to the authenticated user from MongoDB Atlas (avoids multi-user namespace leaks)."""
    user_id = ObjectId(current_user["id"])
    cursor = chats_collection.find({
        "user_id": user_id,
        "$or": [
            {"uploaded_file": {"$ne": None}},
            {"uploaded_files": {"$exists": True, "$not": {"$size": 0}}}
        ]
    })
    active_namespaces = {}
    async for doc in cursor:
        uploaded_files = doc.get("uploaded_files", [])
        if not uploaded_files and doc.get("uploaded_file"):
            uploaded_files = [doc["uploaded_file"]]
        active_namespaces[doc["_id"]] = uploaded_files
    return active_namespaces


@app.get("/index-stats")
async def get_index_stats(current_user: dict = Depends(get_current_user)):
    """Retrieve raw status and namespace stats of the Pinecone index. Protected route."""
    try:
        stats = index.describe_index_stats()
        # Filter namespaces list to only include this user's active chats (for privacy)
        user_id = ObjectId(current_user["id"])
        cursor = chats_collection.find({"user_id": user_id})
        user_chat_ids = {doc["_id"] async for doc in cursor}
        
        stats_dict = stats.to_dict() if hasattr(stats, "to_dict") else dict(stats)
        
        # Filter namespaces
        if "namespaces" in stats_dict:
            filtered_ns = {ns: data for ns, data in stats_dict["namespaces"].items() if ns in user_chat_ids}
            stats_dict["namespaces"] = filtered_ns
            
        return stats_dict
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve index stats: {str(e)}")


@app.get("/chat/{chat_id}/chunks")
async def get_chat_chunks(chat_id: str, limit: int = 100, current_user: dict = Depends(get_current_user)):
    """Retrieve up to `limit` document chunks and their metadata ingested under the given chat namespace."""
    user_id = ObjectId(current_user["id"])
    chat = await chats_collection.find_one({"_id": chat_id, "user_id": user_id})
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found or unauthorized.")
        
    chunks = get_all_chunks(chat_id, limit=limit)
    return chunks


@app.get("/chat/{chat_id}/search")
async def search_chat_chunks(chat_id: str, query: str, current_user: dict = Depends(get_current_user)):
    """Perform a semantic search for a query in the given chat namespace and generate an answer using the LLM."""
    user_id = ObjectId(current_user["id"])
    chat = await chats_collection.find_one({"_id": chat_id, "user_id": user_id})
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found or unauthorized.")

    if not query.strip():
        raise HTTPException(status_code=400, detail="Query string cannot be empty")
    
    # Check if namespace is empty
    if is_store_empty(chat_id):
        raise HTTPException(status_code=400, detail="Please upload a PDF file first.")
        
    # Retrieve matching chunks in the corresponding chat namespace
    matched_docs = search_documents(query, namespace=chat_id, top_k=4)
    
    context = ""
    if matched_docs:
        context = "\n\n---\n\n".join([doc["text"] for doc in matched_docs])

    # Generate answer with LLM using the retrieved context
    answer = query_groq_with_context(query, context)
    
    return {
        "answer": answer,
        "matches": matched_docs
    }
