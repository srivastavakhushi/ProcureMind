import os
from dotenv import load_dotenv

def init_config():
    """Load configuration from environment variables"""
    load_dotenv()
    
    required_vars = ["GOOGLE_API_KEY"]
    missing_vars = [var for var in required_vars if not os.getenv(var)]
    
    if missing_vars:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing_vars)}. "
            "Please set them in .env file or as environment variables."
        )
    
    return {
        "api_key": os.getenv("GOOGLE_API_KEY"),
        # Add other config here
    }