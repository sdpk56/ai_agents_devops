from typing import Dict, Any, List, Optional
import json
import boto3
import os
from botocore.exceptions import ClientError, NoCredentialsError
from openai import AsyncOpenAI
from app.config import settings
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AWSAgent:
    """
    AWS operations agent with real AWS integration
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.aws_configured = False
        self.aws_session = None
        self.ec2_client = None
        self.s3_client = None
        self.current_region = settings.AWS_DEFAULT_REGION or 'us-east-1'
        
        # Initialize AWS if credentials are available
        self._init_aws()
    
    def _init_aws(self):
        """Initialize AWS clients with proper error handling"""
        try:
            # Get credentials directly from settings
            aws_key = settings.AWS_ACCESS_KEY_ID
            aws_secret = settings.AWS_SECRET_ACCESS_KEY
            aws_token = settings.AWS_SESSION_TOKEN
            aws_region = settings.AWS_DEFAULT_REGION or 'us-east-1'
            
            logger.info("=" * 50)
            logger.info("AWS AGENT INITIALIZATION")
            logger.info("=" * 50)
            logger.info(f"AWS Key present: {'Yes' if aws_key else 'No'}")
            logger.info(f"AWS Secret present: {'Yes' if aws_secret else 'No'}")
            logger.info(f"AWS Token present: {'Yes' if aws_token else 'No'}")
            logger.info(f"Token length: {len(aws_token) if aws_token else 0} characters")
            logger.info(f"AWS Region: {aws_region}")
            logger.info(f"Mock mode: {settings.ENABLE_MOCK_MODE}")
            
            # Check if we should use real AWS
            if not aws_key or not aws_secret:
                logger.warning("AWS credentials missing - using mock mode")
                self.aws_configured = False
                return
                
            if settings.ENABLE_MOCK_MODE:
                logger.info("Mock mode enabled - using fake AWS responses")
                self.aws_configured = False
                return
            
            # Create boto3 session with ALL credentials (including token)
            logger.info("Creating boto3 session with credentials...")
            
            session_kwargs = {
                'aws_access_key_id': aws_key,
                'aws_secret_access_key': aws_secret,
                'region_name': aws_region
            }
            
            # CRITICAL: Add session token for temporary credentials
            if aws_token:
                session_kwargs['aws_session_token'] = aws_token
                logger.info("✅ Session token added to boto3 session")
            
            self.aws_session = boto3.Session(**session_kwargs)
            
            # Test credentials with STS
            logger.info("Testing credentials with STS...")
            sts = self.aws_session.client('sts')
            identity = sts.get_caller_identity()
            logger.info(f"✅ SUCCESS! Authenticated as: {identity['Arn']}")
            
            # Initialize clients
            logger.info(f"Initializing EC2 client for region {aws_region}...")
            self.ec2_client = self.aws_session.client('ec2', region_name=aws_region)
            
            logger.info("Initializing S3 client...")
            self.s3_client = self.aws_session.client('s3')
            
            self.aws_configured = True
            logger.info("✅ AWS agent fully initialized and ready!")
            logger.info("=" * 50)
            
        except NoCredentialsError as e:
            logger.error(f"No AWS credentials found: {e}")
            self.aws_configured = False
        except ClientError as e:
            logger.error(f"AWS ClientError: {e}")
            error_code = e.response['Error']['Code']
            if error_code == 'InvalidClientTokenId':
                logger.error("❌ Invalid Client Token ID - session token issue")
            elif error_code == 'AuthFailure':
                logger.error("❌ Authentication failure - check system time")
            self.aws_configured = False
        except Exception as e:
            logger.error(f"Unexpected error initializing AWS: {e}")
            import traceback
            logger.error(traceback.format_exc())
            self.aws_configured = False
    
    def _get_aws_session(self):
        """Get or create AWS session with current credentials"""
        if not self.aws_configured:
            logger.warning("AWS not configured, returning None")
            return None
            
        try:
            # Test if session is still valid with a lightweight call
            sts = self.aws_session.client('sts')
            sts.get_caller_identity()
            return self.aws_session
        except Exception as e:
            logger.warning(f"Session validation failed, reinitializing: {e}")
            self._init_aws()
            return self.aws_session if self.aws_configured else None
    
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """Process AWS-related requests"""
        try:
            request_type = self._determine_request_type(user_input)
            logger.info(f"Processing AWS request type: {request_type}")
            
            # If AWS is not configured, use mock responses
            if not self.aws_configured:
                logger.info("Using mock AWS response")
                mock_response = await self._get_mock_response(request_type, user_input)
                return {
                    'success': True,
                    'type': request_type,
                    'real_aws': False,
                    **mock_response
                }
            
            # Process with real AWS
            if request_type == 'ec2':
                result = await self._handle_ec2(user_input)
            elif request_type == 's3':
                result = await self._handle_s3(user_input)
            elif request_type == 'lambda':
                result = await self._handle_lambda(user_input)
            elif request_type == 'cost':
                result = await self._handle_cost(user_input)
            elif request_type == 'vpc':
                result = await self._handle_vpc(user_input)
            elif request_type == 'iam':
                result = await self._handle_iam(user_input)
            else:
                result = await self._general_aws_help(user_input)
            
            return {
                'success': True,
                'type': request_type,
                'real_aws': True,
                **result
            }
            
        except NoCredentialsError:
            logger.error("AWS credentials not found")
            return {
                'success': False,
                'error': 'AWS credentials not found',
                'suggestion': 'Please check your AWS credentials in .env file'
            }
        except ClientError as e:
            error_code = e.response['Error']['Code']
            error_msg = e.response['Error']['Message']
            logger.error(f"AWS API Error: {error_code} - {error_msg}")
            
            return {
                'success': False,
                'error': f"AWS Error: {error_msg}",
                'code': error_code
            }
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {
                'success': False,
                'error': str(e)
            }
    
    def _determine_request_type(self, user_input: str) -> str:
        """Determine AWS request type"""
        input_lower = user_input.lower()
        
        if any(word in input_lower for word in ['ec2', 'instance', 'instances']):
            return 'ec2'
        elif any(word in input_lower for word in ['s3', 'bucket', 'storage']):
            return 's3'
        elif any(word in input_lower for word in ['lambda', 'function']):
            return 'lambda'
        elif any(word in input_lower for word in ['cost', 'billing', 'price']):
            return 'cost'
        elif any(word in input_lower for word in ['vpc', 'subnet', 'network']):
            return 'vpc'
        elif any(word in input_lower for word in ['iam', 'role', 'policy', 'permission']):
            return 'iam'
        else:
            return 'general'
    
    async def _handle_ec2(self, user_input: str) -> Dict:
        """Handle EC2-related requests with real AWS"""
        try:
            session = self._get_aws_session()
            if not session:
                return await self._get_mock_response('ec2', user_input)
            
            # Check if user wants to list instances
            if any(word in user_input.lower() for word in ['list', 'show', 'get', 'describe']):
                return await self._list_ec2_instances(user_input)
            
            # Otherwise provide guidance with AI
            instances_result = await self._list_ec2_instances(user_input)
            
            prompt = f"""
            Provide EC2 guidance for:
            {user_input}
            
            Current instances: {json.dumps(instances_result.get('instances', []), indent=2)}
            
            Include:
            1. Instance type recommendations based on current usage
            2. Configuration best practices
            3. Cost optimization tips
            4. Security considerations
            """
            
            response = await self.client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": "You are an AWS EC2 expert with access to real instance data."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2
            )
            
            return {
                'advice': response.choices[0].message.content,
                'instances': instances_result.get('instances', []),
                'total_instances': instances_result.get('total_instances', 0),
                'running_instances': instances_result.get('running_instances', 0),
                'region': self.current_region
            }
            
        except Exception as e:
            logger.error(f"Error in _handle_ec2: {e}")
            return {'error': str(e)}
    
    async def _list_ec2_instances(self, user_input: str) -> Dict:
        """List actual EC2 instances"""
        try:
            session = self._get_aws_session()
            if not session:
                return {
                    'instances': [],
                    'total_instances': 0,
                    'running_instances': 0
                }
            
            # Extract region from input if specified
            region = self._extract_region(user_input) or self.current_region
            
            # Create region-specific client
            ec2 = session.client('ec2', region_name=region)
            
            # Describe instances
            response = ec2.describe_instances()
            
            instances = []
            running_count = 0
            
            for reservation in response['Reservations']:
                for instance in reservation['Instances']:
                    state = instance['State']['Name']
                    if state == 'running':
                        running_count += 1
                    
                    # Get instance name from tags
                    name = 'Unnamed'
                    if 'Tags' in instance:
                        for tag in instance['Tags']:
                            if tag['Key'] == 'Name':
                                name = tag['Value']
                                break
                    
                    instances.append({
                        'id': instance['InstanceId'],
                        'name': name,
                        'type': instance['InstanceType'],
                        'state': state,
                        'az': instance['Placement']['AvailabilityZone'],
                        'public_ip': instance.get('PublicIpAddress'),
                        'private_ip': instance.get('PrivateIpAddress'),
                        'launch_time': instance['LaunchTime'].isoformat() if instance.get('LaunchTime') else None,
                        'vpc_id': instance.get('VpcId'),
                        'subnet_id': instance.get('SubnetId')
                    })
            
            logger.info(f"Found {len(instances)} instances in {region}")
            
            return {
                'instances': instances,
                'total_instances': len(instances),
                'running_instances': running_count,
                'region': region
            }
            
        except ClientError as e:
            logger.error(f"Error listing EC2 instances: {e}")
            return {
                'instances': [],
                'total_instances': 0,
                'running_instances': 0,
                'error': str(e)
            }
    
    async def _handle_s3(self, user_input: str) -> Dict:
        """Handle S3-related requests with real AWS"""
        try:
            session = self._get_aws_session()
            if not session:
                return await self._get_mock_response('s3', user_input)
            
            s3 = session.client('s3')
            
            if 'list' in user_input.lower() or 'show' in user_input.lower():
                return await self._list_s3_buckets(user_input)
            
            buckets_result = await self._list_s3_buckets(user_input)
            
            prompt = f"""
            Provide S3 guidance for:
            {user_input}
            
            Current buckets: {json.dumps(buckets_result.get('buckets', []), indent=2)}
            
            Include best practices for bucket configuration, security, and cost optimization.
            """
            
            response = await self.client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": "You are an AWS S3 expert."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2
            )
            
            return {
                'advice': response.choices[0].message.content,
                'buckets': buckets_result.get('buckets', []),
                'total_buckets': buckets_result.get('total_buckets', 0)
            }
            
        except Exception as e:
            logger.error(f"Error in _handle_s3: {e}")
            return {'error': str(e)}
    
    async def _list_s3_buckets(self, user_input: str) -> Dict:
        """List actual S3 buckets"""
        try:
            session = self._get_aws_session()
            if not session:
                return {'buckets': [], 'total_buckets': 0}
            
            s3 = session.client('s3')
            response = s3.list_buckets()
            
            buckets = []
            for bucket in response['Buckets']:
                try:
                    location = s3.get_bucket_location(Bucket=bucket['Name'])
                    region = location['LocationConstraint'] or 'us-east-1'
                except:
                    region = 'unknown'
                
                buckets.append({
                    'name': bucket['Name'],
                    'creation_date': bucket['CreationDate'].isoformat(),
                    'region': region
                })
            
            logger.info(f"Found {len(buckets)} S3 buckets")
            
            return {
                'buckets': buckets,
                'total_buckets': len(buckets)
            }
            
        except ClientError as e:
            logger.error(f"Error listing S3 buckets: {e}")
            return {'buckets': [], 'total_buckets': 0, 'error': str(e)}
    
    def _extract_region(self, user_input: str) -> Optional[str]:
        """Extract AWS region from user input"""
        import re
        region_pattern = r'us-east-1|us-east-2|us-west-1|us-west-2|eu-west-1|eu-central-1|ap-southeast-1|ap-northeast-1'
        match = re.search(region_pattern, user_input)
        return match.group(0) if match else None
    
    async def _get_mock_response(self, request_type: str, user_input: str) -> Dict:
        """Return mock response when AWS is not configured"""
        mock_responses = {
            'ec2': {
                'advice': "Running in mock mode. Configure AWS to see real instances.",
                'instances': [],
                'total_instances': 0,
                'running_instances': 0,
                'mock': True
            },
            's3': {
                'advice': "Running in mock mode. Configure AWS to see real buckets.",
                'buckets': [],
                'total_buckets': 0,
                'mock': True
            }
        }
        
        return mock_responses.get(request_type, {
            'advice': "AWS agent is in mock mode.",
            'mock': True
        })
    
    async def _handle_lambda(self, user_input: str) -> Dict:
        """Handle Lambda-related requests"""
        return await self._general_aws_help(user_input)
    
    async def _handle_cost(self, user_input: str) -> Dict:
        """Handle cost-related requests"""
        return await self._general_aws_help(user_input)
    
    async def _handle_vpc(self, user_input: str) -> Dict:
        """Handle VPC-related requests"""
        return await self._general_aws_help(user_input)
    
    async def _handle_iam(self, user_input: str) -> Dict:
        """Handle IAM-related requests"""
        return await self._general_aws_help(user_input)
    
    async def _general_aws_help(self, user_input: str) -> Dict:
        """Provide general AWS assistance"""
        prompt = f"""
        Provide AWS guidance for:
        {user_input}
        
        Include service recommendations, best practices, and implementation steps.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an AWS solutions architect."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )
        
        return {
            'advice': response.choices[0].message.content
        }
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        capabilities = [
            'EC2 instance management',
            'S3 bucket operations',
            'Lambda function guidance',
            'Cost optimization',
            'VPC networking',
            'IAM security'
        ]
        
        if self.aws_configured:
            capabilities.append(f'✅ Connected to real AWS ({self.current_region})')
            # Add instance count if available
            try:
                if self.ec2_client:
                    response = self.ec2_client.describe_instances(MaxResults=1)
                    capabilities.append('📊 Ready to show your AWS resources')
            except:
                pass
        else:
            capabilities.append('⚠️ Mock mode - Set ENABLE_MOCK_MODE=false to use real AWS')
            
        return capabilities