import os
from dotenv import load_dotenv
import boto3
from app.config import settings

print("=" * 60)
print("AWS AGENT SETTINGS DEBUG")
print("=" * 60)

# Load .env directly to compare
load_dotenv(override=True)

print("\n📁 Direct os.environ:")
print(f"  AWS_ACCESS_KEY_ID: {os.environ.get('AWS_ACCESS_KEY_ID', 'Not found')[:10]}...")
print(f"  AWS_SECRET_ACCESS_KEY: {'✅ Set' if os.environ.get('AWS_SECRET_ACCESS_KEY') else '❌ Not set'}")
print(f"  AWS_SESSION_TOKEN: {'✅ Set' if os.environ.get('AWS_SESSION_TOKEN') else '❌ Not set'}")
print(f"  Token length: {len(os.environ.get('AWS_SESSION_TOKEN', ''))} chars")

print("\n📁 Pydantic settings (from app.config):")
print(f"  AWS_ACCESS_KEY_ID: {settings.AWS_ACCESS_KEY_ID[:10] if settings.AWS_ACCESS_KEY_ID else 'None'}...")
print(f"  AWS_SECRET_ACCESS_KEY: {'✅ Set' if settings.AWS_SECRET_ACCESS_KEY else '❌ Not set'}")
print(f"  AWS_SESSION_TOKEN: {'✅ Set' if settings.AWS_SESSION_TOKEN else '❌ Not set'}")
print(f"  Token length: {len(settings.AWS_SESSION_TOKEN or '')} chars")

print("\n🔧 Testing with settings credentials...")

try:
    # Test with settings credentials
    session = boto3.Session(
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        aws_session_token=settings.AWS_SESSION_TOKEN,
        region_name=settings.AWS_DEFAULT_REGION or 'us-east-1'
    )
    
    sts = session.client('sts')
    identity = sts.get_caller_identity()
    print(f"✅ SUCCESS with settings! Connected as: {identity['Arn']}")
    
except Exception as e:
    print(f"❌ Error with settings: {e}")