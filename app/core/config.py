# app/core/config.py
import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_PASS1_MODEL = os.getenv("GEMINI_PASS1_MODEL", "gemini-3.5-flash")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
CHROMA_DB_PATH = os.getenv("CHROMA_DB_PATH", "data/chromadb")
IMAGES_DIR = os.getenv("IMAGES_DIR", "images")
DAILY_API_CAP = int(os.getenv("DAILY_API_CAP", "200"))
