from typing import Dict, List, Optional
import boto3
from botocore.exceptions import ClientError
from app.config import settings

class AWSManager:
    """
    Utility class for AWS operations
    """
    
    def __init__(self, region: str = None):
        self.region = region or settings.AWS_DEFAULT_REGION
        self.session = boto3.Session(
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=self.region
        )
        self.clients = {}
    
    def _get_client(self, service: str):
        """Get or create AWS client"""
        if service not in self.clients:
            self.clients[service] = self.session.client(service)
        return self.clients[service]
    
    def list_ec2_instances(self, filters: Optional[List[Dict]] = None) -> Dict:
        """List EC2 instances"""
        try:
            ec2 = self._get_client('ec2')
            response = ec2.describe_instances(Filters=filters or [])
            
            instances = []
            for reservation in response['Reservations']:
                for instance in reservation['Instances']:
                    instances.append({
                        'InstanceId': instance['InstanceId'],
                        'InstanceType': instance['InstanceType'],
                        'State': instance['State']['Name'],
                        'LaunchTime': instance['LaunchTime'].isoformat(),
                        'PublicIpAddress': instance.get('PublicIpAddress'),
                        'PrivateIpAddress': instance.get('PrivateIpAddress'),
                        'Tags': {t['Key']: t['Value'] for t in instance.get('Tags', [])}
                    })
            
            return {
                'success': True,
                'instances': instances,
                'count': len(instances)
            }
            
        except ClientError as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def list_s3_buckets(self) -> Dict:
        """List S3 buckets"""
        try:
            s3 = self._get_client('s3')
            response = s3.list_buckets()
            
            buckets = []
            for bucket in response['Buckets']:
                try:
                    location = s3.get_bucket_location(Bucket=bucket['Name'])
                    region = location['LocationConstraint'] or 'us-east-1'
                except:
                    region = 'unknown'
                
                buckets.append({
                    'Name': bucket['Name'],
                    'CreationDate': bucket['CreationDate'].isoformat(),
                    'Region': region
                })
            
            return {
                'success': True,
                'buckets': buckets,
                'count': len(buckets)
            }
            
        except ClientError as e:
            return {
                'success': False,
                'error': str(e)
            }