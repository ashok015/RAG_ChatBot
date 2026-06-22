import motor.motor_asyncio
from backend.config import MONGODB_URI

# Initialize async MongoDB Client
client = motor.motor_asyncio.AsyncIOMotorClient(MONGODB_URI)

try:
    default_db = client.get_default_database()
    db_name = default_db.name if default_db is not None else "pdf_chatbot"
except Exception:
    db_name = "pdf_chatbot"

if db_name == "admin" or not db_name:
    db_name = "pdf_chatbot"


db = client[db_name]

# Helper collections
users_collection = db["users"]
chats_collection = db["chats"]

async def init_db():
    """Create unique indexes and initialize db state if necessary."""
    # Ensure email is unique across user records
    await users_collection.create_index("email", unique=True)
    # Ensure index on user_id for efficient chat retrieval
    await chats_collection.create_index("user_id")
