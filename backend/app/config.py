from pydantic_settings import BaseSettings
from pydantic import ConfigDict, Field
from typing import Optional
import os
from dotenv import load_dotenv

# Force load .env file at the VERY BEGINNING
env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
load_dotenv(dotenv_path=env_path, override=True)
print(f"📁 Loading .env from: {env_path}")

class Settings(BaseSettings):
    # OpenAI
    OPENAI_API_KEY: str = Field(default="", validation_alias="OPENAI_API_KEY")
    
    # AWS Configuration
    AWS_ACCESS_KEY_ID: Optional[str] = Field(default=None, validation_alias="AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY: Optional[str] = Field(default=None, validation_alias="AWS_SECRET_ACCESS_KEY")
    AWS_SESSION_TOKEN: Optional[str] = Field(default=None, validation_alias="AWS_SESSION_TOKEN")
    AWS_DEFAULT_REGION: str = Field(default="us-east-1", validation_alias="AWS_DEFAULT_REGION")
    
    # Database
    MONGODB_URI: str = Field(default="mongodb://localhost:27017", validation_alias="MONGODB_URI")
    REDIS_URL: str = Field(default="redis://localhost:6379", validation_alias="REDIS_URL")
    
    # Server
    PORT: int = Field(default=8000, validation_alias="PORT")
    ENVIRONMENT: str = Field(default="development", validation_alias="ENVIRONMENT")
    
    # Agent config
    AGENT_TIMEOUT: int = Field(default=30000, validation_alias="AGENT_TIMEOUT")
    MAX_CONTEXT_LENGTH: int = Field(default=4000, validation_alias="MAX_CONTEXT_LENGTH")
    ENABLE_MOCK_MODE: bool = Field(default=True, validation_alias="ENABLE_MOCK_MODE")
    
    model_config = ConfigDict(
        extra="ignore",
        case_sensitive=False,
        env_file=".env",
        env_file_encoding="utf-8",
        populate_by_name=True
    )

# Create settings instance
settings = Settings()

# Print debug info
if settings.ENVIRONMENT == "development":
    print("\n🔧 Configuration loaded:")
    print(f"  - AWS_ACCESS_KEY_ID: {'✅ Set' if settings.AWS_ACCESS_KEY_ID else '❌ Not set'}")
    if settings.AWS_ACCESS_KEY_ID:
        print(f"    Prefix: {settings.AWS_ACCESS_KEY_ID[:10]}...")
    print(f"  - AWS_SECRET_ACCESS_KEY: {'✅ Set' if settings.AWS_SECRET_ACCESS_KEY else '❌ Not set'}")
    print(f"  - AWS_SESSION_TOKEN: {'✅ Set' if settings.AWS_SESSION_TOKEN else '❌ Not set'}")
    if settings.AWS_SESSION_TOKEN:
        print(f"    Length: {len(settings.AWS_SESSION_TOKEN)} characters")
    print(f"  - AWS_DEFAULT_REGION: {settings.AWS_DEFAULT_REGION}")
    print(f"  - ENABLE_MOCK_MODE: {settings.ENABLE_MOCK_MODE}")
    print(f"  - OPENAI_API_KEY: {'✅ Set' if settings.OPENAI_API_KEY else '❌ Not set'}\n")