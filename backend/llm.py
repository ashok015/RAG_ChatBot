from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

from backend.config import GROQ_API_KEY, GROQ_API_URL


def query_groq_with_context(question: str, context: str) -> str:
    """Queries the Groq model with the provided question and retrieved document context."""
    # Only override the base URL if it's not the default to prevent routing errors in the SDK
    api_base = None
    if GROQ_API_URL and GROQ_API_URL not in ("https://api.groq.com/v1", "https://api.groq.com/openai/v1"):
        api_base = GROQ_API_URL

    llm = ChatGroq(
        api_key=GROQ_API_KEY,
        groq_api_base=api_base,
        model="llama-3.3-70b-versatile",
        temperature=0.3  # slight temperature for natural conversational flow
    )

    prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are a helpful and friendly AI assistant.\n\n"
            "GUIDELINES:\n"
            "1. If the user greets you (e.g., 'hi', 'hello', 'hey', 'good morning') or makes casual small talk "
            "(e.g., 'how are you', 'what is your name'), respond politely, naturally, and welcomingly. "
            "Do NOT reference the document or say you cannot find it in the document for general greetings.\n"
            "2. If the user asks a question about the document, use the context provided below to answer "
            "as accurately as possible. If the context does not contain the answer, state that you cannot "
            "find the answer in the document.\n"
            "3. Format your response cleanly and structure it using markdown.\n"
            "   - Break down the information topic-by-topic.\n"
            "   - Use bold topic headers (e.g., **Topic Name** or ### Topic Name).\n"
            "   - Use bullet points (- or *) or numbered lists (1., 2.) for the details under each topic.\n"
            "   - Always put double newlines (\\n\\n) between different topics and sections, and put each list item on a separate line.\n"
            "   - Avoid returning single long blocks of paragraph text or inline lists without newlines.\n\n"
            "DOCUMENT CONTEXT:\n{context}"
        )),
        ("user", "{question}")
    ])

    chain = prompt | llm
    response = chain.invoke({"question": question, "context": context})
    return response.content
