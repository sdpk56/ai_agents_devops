import os
from dotenv import load_dotenv
from pathlib import Path

print("🔍 DEBUGGING ENVIRONMENT VARIABLES")
print("=" * 50)

# Check if .env file exists
env_path = Path('.env')
print(f".env file exists: {env_path.exists()}")
if env_path.exists():
    print(f".env file path: {env_path.absolute()}")
    
    # Read raw file content (without loading)
    with open(env_path, 'r') as f:
        content = f.read()
        print("\n📄 Raw .env content (credentials hidden):")
        for line in content.split('\n'):
            if line.strip() and not line.startswith('#'):
                key = line.split('=')[0] if '=' in line else line
                if 'KEY' in key or 'SECRET' in key:
                    print(f"  {key}=*****")
                else:
                    print(f"  {line}")
    
    # Load the .env file
    load_dotenv(env_path, override=True)
    print("\n✅ .env file loaded with dotenv")
else:
    print("❌ .env file not found!")
    load_dotenv()  # Try default location

print("\n📊 Environment variables after loading:")
print("-" * 30)

# Check AWS variables
aws_key = os.getenv('AWS_ACCESS_KEY_ID')
aws_secret = os.getenv('AWS_SECRET_ACCESS_KEY')
aws_region = os.getenv('AWS_DEFAULT_REGION')
mock_mode = os.getenv('ENABLE_MOCK_MODE')

print(f"AWS_ACCESS_KEY_ID: {'✅ Set' if aws_key else '❌ NOT SET'}")
if aws_key:
    print(f"  Prefix: {aws_key[:5]}...{aws_key[-5:]}")
    
print(f"AWS_SECRET_ACCESS_KEY: {'✅ Set' if aws_secret else '❌ NOT SET'}")
print(f"AWS_DEFAULT_REGION: {aws_region or 'NOT SET'}")
print(f"ENABLE_MOCK_MODE: {mock_mode or 'NOT SET'}")

# Check OpenAI
openai_key = os.getenv('OPENAI_API_KEY')
print(f"OPENAI_API_KEY: {'✅ Set' if openai_key else '❌ NOT SET'}")

print("\n🔧 Testing boto3 with these credentials:")
print("-" * 30)

if aws_key and aws_secret:
    try:
        import boto3
        session = boto3.Session(
            aws_access_key_id=aws_key,
            aws_secret_access_key=aws_secret,
            region_name=aws_region or 'us-east-1'
        )
        
        # Test STS
        sts = session.client('sts')
        identity = sts.get_caller_identity()
        print(f"✅ STS Success! Account: {identity['Account']}")
        
        # Test EC2
        ec2 = session.client('ec2', region_name=aws_region or 'us-east-1')
        instances = ec2.describe_instances(MaxResults=5)
        print(f"✅ EC2 Success!")
        
    except Exception as e:
        print(f"❌ Boto3 Error: {e}")
else:
    print("❌ Cannot test boto3 - missing credentials")

print("\n💡 TIP: Make sure there are NO spaces around the = in your .env file")
print("Example: AWS_ACCESS_KEY_ID=AKIA... (no spaces)")