import os
import sys
import json
import zipfile
import urllib.request
import urllib.error
import mimetypes
from pymongo import MongoClient

# Add root directory to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.config import MONGODB_URI

# Programmatically build a mock .docx file
def create_mock_docx(file_path, text_content):
    with zipfile.ZipFile(file_path, 'w') as docx:
        xml_content = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
            <w:body>
                <w:p>
                    <w:r>
                        <w:t>{text_content}</w:t>
                    </w:r>
                </w:p>
            </w:body>
        </w:document>"""
        docx.writestr('word/document.xml', xml_content)

def make_request(url, data=None, headers=None, method='POST'):
    if headers is None:
        headers = {}
    
    body = None
    if data is not None:
        if isinstance(data, dict):
            body = json.dumps(data).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        else:
            body = data  # raw bytes for multipart
            
    req = urllib.request.Request(
        url,
        data=body,
        headers=headers,
        method=method
    )
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        print(f"HTTP Error {e.code}: {e.read().decode('utf-8')}")
        sys.exit(1)
    except Exception as e:
        print(f"Connection Error: {e}")
        sys.exit(1)

def main():
    print("Starting multi-file/format upload integration test...")
    
    # Define files to create
    txt_path = "scratch/test_doc1.txt"
    csv_path = "scratch/test_doc2.csv"
    docx_path = "scratch/test_doc3.docx"
    
    os.makedirs("scratch", exist_ok=True)
    
    # 1. Create test documents
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("The secret code word is Antigravity.")
        
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("animal,cat,dog,elephant\nfruit,apple,banana,cherry\n")
        
    create_mock_docx(docx_path, "The capital of Australia is Canberra. It is a planned city.")
    
    # 2. Login to get JWT Token
    print("Logging in...")
    email = "testuser@example.com"
    status, login_res = make_request("http://localhost:8000/auth/login", {
        "email": email,
        "password": "NewPassword123"
    })
    assert status == 200, "Login failed"
    token = login_res["access_token"]
    print("Login successful.")
    
    # 3. Create a new chat session
    chat_id = f"test_chat_{os.urandom(4).hex()}"
    print(f"Creating test chat session: {chat_id}")
    status, chat_res = make_request(
        "http://localhost:8000/chats",
        {"id": chat_id, "name": "Multi-File Test Chat"},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert status == 200, "Failed to create chat"
    print("Chat session created.")
    
    # 4. Upload all 3 files in a single request (Multipart/form-data)
    print("Uploading multiple formats (TXT, CSV, DOCX)...")
    boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
    body = bytearray()
    
    for path in [txt_path, csv_path, docx_path]:
        filename = os.path.basename(path)
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="files"; filename="{filename}"\r\n'.encode())
        body.extend(f"Content-Type: {mimetypes.guess_type(path)[0] or 'application/octet-stream'}\r\n\r\n".encode())
        with open(path, "rb") as f:
            body.extend(f.read())
        body.extend(b"\r\n")
        
    body.extend(f"--{boundary}--\r\n".encode())
    
    status, upload_res = make_request(
        f"http://localhost:8000/upload-files?chat_id={chat_id}",
        data=bytes(body),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}"
        }
    )
    assert status == 200, f"Upload failed: {upload_res}"
    print(f"Upload successful: {upload_res}")
    
    # 5. Query for CSV info
    print("Querying database about CSV file (animals)...")
    status, query_res = make_request(
        "http://localhost:8000/query",
        {"question": "what animals are listed?", "chat_id": chat_id},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert status == 200
    print(f"Answer: {query_res['answer']}")
    
    # 6. Query for TXT secret code word
    print("Querying database about TXT file (secret code word)...")
    status, query_res = make_request(
        "http://localhost:8000/query",
        {"question": "what is the secret code word?", "chat_id": chat_id},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert status == 200
    print(f"Answer: {query_res['answer']}")
    assert "antigravity" in query_res["answer"].lower(), "Verification failed: Secret code word was not retrieved."
    
    # 7. Delete TXT document
    print(f"Deleting single file 'test_doc1.txt'...")
    status, delete_res = make_request(
        "http://localhost:8000/delete-file",
        {"chat_id": chat_id, "filename": "test_doc1.txt"},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert status == 200, f"Delete failed: {delete_res}"
    print("File deleted successfully.")
    
    # 8. Query again for TXT secret code word, verify it is gone
    print("Re-querying database about secret code word...")
    status, query_res2 = make_request(
        "http://localhost:8000/query",
        {"question": "what is the secret code word?", "chat_id": chat_id},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert status == 200
    print(f"Answer: {query_res2['answer']}")
    assert "antigravity" not in query_res2["answer"].lower(), "Verification failed: Deleted file content is still accessible!"
    print("Verified: Deleted file content is no longer searchable.")
    
    # 9. Connect to MongoDB to verify uploaded_files list
    client = MongoClient(MONGODB_URI)
    db = client.get_default_database()
    chat_doc = db["chats"].find_one({"_id": chat_id})
    assert chat_doc is not None
    assert "test_doc1.txt" not in chat_doc.get("uploaded_files", [])
    assert "test_doc2.csv" in chat_doc.get("uploaded_files", [])
    assert "test_doc3.docx" in chat_doc.get("uploaded_files", [])
    print("Verified MongoDB state: correct list of active files is preserved.")
    
    # Clean up test files
    for path in [txt_path, csv_path, docx_path]:
        if os.path.exists(path):
            os.remove(path)
            
    print("\nALL MULTI-FILE AND MULTI-FORMAT UPLOAD INTEGRATION TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    main()
