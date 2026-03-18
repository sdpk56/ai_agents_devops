import boto3
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def test_aws_connection():
    """Test AWS credentials and permissions"""
    print("\n=== Testing AWS Connection ===\n")
    
    # Check credentials
    access_key = os.getenv('AWS_ACCESS_KEY_ID')
    secret_key = os.getenv('AWS_SECRET_ACCESS_KEY')
    region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
    
    print(f"AWS Region: {region}")
    print(f"Access Key: {'✅ Present' if access_key else '❌ Missing'}")
    print(f"Secret Key: {'✅ Present' if secret_key else '❌ Missing'}")
    
    if not access_key or not secret_key:
        print("\n❌ AWS credentials not found in environment")
        return False
    
    try:
        # Create session
        session = boto3.Session(
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region
        )
        
        # Test EC2
        print("\n🔍 Testing EC2 access...")
        ec2 = session.client('ec2', region_name=region)
        instances = ec2.describe_instances(MaxResults=5)
        
        instance_count = sum(len(r['Instances']) for r in instances['Reservations'])
        print(f"✅ Successfully accessed EC2")
        print(f"   Found {instance_count} instances")
        
        # Test S3
        print("\n🔍 Testing S3 access...")
        s3 = session.client('s3')
        buckets = s3.list_buckets()
        print(f"✅ Successfully accessed S3")
        print(f"   Found {len(buckets['Buckets'])} buckets")
        
        print("\n✅ AWS connection successful!")
        return True
        
    except Exception as e:
        print(f"\n❌ AWS connection failed: {e}")
        return False

if __name__ == "__main__":
    test_aws_connection()