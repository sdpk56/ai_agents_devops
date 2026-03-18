import os
import boto3
from dotenv import load_dotenv

# Load .env file
load_dotenv(override=True)

print("=" * 60)
print("SIMPLE AWS CREDENTIALS TEST")
print("=" * 60)

# Get credentials directly from environment
access_key = os.environ.get('AWS_ACCESS_KEY_ID')
secret_key = os.environ.get('AWS_SECRET_ACCESS_KEY')
session_token = os.environ.get('AWS_SESSION_TOKEN')
region = os.environ.get('AWS_DEFAULT_REGION', 'us-east-1')

print(f"\n📁 Credentials from environment:")
print(f"  AWS_ACCESS_KEY_ID: {access_key[:10]}...{access_key[-5:] if access_key else 'None'}")
print(f"  AWS_SECRET_ACCESS_KEY: {'✅ Set' if secret_key else '❌ Not set'}")
print(f"  AWS_SESSION_TOKEN: {'✅ Set' if session_token else '❌ Not set'}")
print(f"  Token length: {len(session_token) if session_token else 0} characters")
print(f"  AWS_DEFAULT_REGION: {region}")

print("\n🔧 Testing boto3 with explicit credentials...")

try:
    # Create session with explicit credentials
    session = boto3.Session(
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        aws_session_token=session_token,
        region_name=region
    )
    
    # Test STS
    sts = session.client('sts')
    identity = sts.get_caller_identity()
    print(f"\n✅ SUCCESS! Connected as: {identity['Arn']}")
    
    # Test EC2
    ec2 = session.client('ec2')
    instances = ec2.describe_instances(MaxResults=5)
    instance_count = sum(len(r['Instances']) for r in instances['Reservations'])
    print(f"✅ Found {instance_count} EC2 instances")
    
except Exception as e:
    print(f"\n❌ Error: {e}")
    
    # Try to get more details about the error
    error_str = str(e)
    if "InvalidClientTokenId" in error_str:
        print("\n🔍 This usually means:")
        print("  1. The session token has expired (temporary credentials last 1-12 hours)")
        print("  2. The session token has hidden characters or line breaks")
        print("  3. The access key and token don't match")
        
        # Show token preview
        if session_token:
            print(f"\n📄 Token preview (first 50 chars): {session_token[:50]}...")
            print(f"   Token preview (last 50 chars): ...{session_token[-50:]}")
            
            # Check for hidden characters
            import re
            if re.search(r'\s', session_token):
                print("⚠️  WARNING: Token contains whitespace characters!")