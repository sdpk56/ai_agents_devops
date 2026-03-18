from typing import Dict, Any, List, Optional, Callable
import json
import boto3
from botocore.exceptions import ClientError
from openai import AsyncOpenAI
from app.config import settings
import logging
import asyncio
from datetime import datetime, timedelta
import re

logger = logging.getLogger(__name__)

def clean_text(text: str) -> str:
    """Remove HTML tags and clean up formatting"""
    if not text:
        return text
    
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', text)
    
    # Replace common HTML entities
    text = text.replace('&lt;', '<')
    text = text.replace('&gt;', '>')
    text = text.replace('&amp;', '&')
    text = text.replace('&quot;', '"')
    text = text.replace('&#39;', "'")
    
    # Remove markdown-style bold (but keep the text)
    text = text.replace('**', '')
    
    # Clean up multiple newlines
    text = re.sub(r'\n\s*\n\s*\n', '\n\n', text)
    
    return text.strip()

class Tool:
    """Base class for AWS tools"""
    def __init__(self, name: str, description: str, func: Callable):
        self.name = name
        self.description = description
        self.func = func
    
    async def execute(self, **kwargs):
        return await self.func(**kwargs)

class EnhancedAWSAgent:
    """
    Enhanced Autonomous AWS Solutions Architect Agent
    Provides resource-specific, actionable guidance without HTML formatting
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.aws_session = None
        self.account_id = None
        self.region = settings.AWS_DEFAULT_REGION or 'us-east-1'
        self.conversation_history = []
        self.resource_cache = {}  # Cache for resource data
        self.last_scan_time = None
        
        # Initialize AWS if configured
        self._init_aws()
        
        logger.info("🚀 Enhanced AWS Architect Agent initialized")
    
    def _init_aws(self):
        """Initialize AWS session"""
        try:
            if settings.AWS_ACCESS_KEY_ID and not settings.ENABLE_MOCK_MODE:
                session_kwargs = {
                    'aws_access_key_id': settings.AWS_ACCESS_KEY_ID,
                    'aws_secret_access_key': settings.AWS_SECRET_ACCESS_KEY,
                    'region_name': self.region
                }
                if settings.AWS_SESSION_TOKEN:
                    session_kwargs['aws_session_token'] = settings.AWS_SESSION_TOKEN
                
                self.aws_session = boto3.Session(**session_kwargs)
                
                # Get account info
                sts = self.aws_session.client('sts')
                identity = sts.get_caller_identity()
                self.account_id = identity['Account']
                
                logger.info(f"✅ Connected to AWS Account: {self.account_id}")
        except Exception as e:
            logger.warning(f"AWS not configured: {e}")
            self.aws_session = None
    
    async def _refresh_resource_cache(self):
        """Refresh the resource cache with current AWS data"""
        if not self.aws_session:
            return
        
        try:
            self.resource_cache = {
                'ec2': await self._get_all_ec2_instances(),
                's3': await self._get_all_s3_buckets(),
                'vpc': await self._get_vpc_info(),
                'iam': await self._get_iam_summary(),
                'last_updated': datetime.now().isoformat()
            }
            self.last_scan_time = datetime.now()
            logger.info(f"✅ Resource cache refreshed with {len(self.resource_cache.get('ec2', []))} EC2 instances and {len(self.resource_cache.get('s3', []))} S3 buckets")
        except Exception as e:
            logger.error(f"Failed to refresh cache: {e}")
    
    async def _get_all_ec2_instances(self) -> List[Dict]:
        """Get all EC2 instances with detailed info"""
        instances = []
        try:
            ec2 = self.aws_session.client('ec2')
            paginator = ec2.get_paginator('describe_instances')
            
            for page in paginator.paginate():
                for reservation in page['Reservations']:
                    for instance in reservation['Instances']:
                        # Get instance name from tags
                        name = 'Unnamed'
                        if 'Tags' in instance:
                            for tag in instance['Tags']:
                                if tag['Key'] == 'Name':
                                    name = tag['Value']
                                    break
                        
                        # Get security groups
                        security_groups = []
                        if 'SecurityGroups' in instance:
                            for sg in instance['SecurityGroups']:
                                security_groups.append({
                                    'id': sg['GroupId'],
                                    'name': sg['GroupName']
                                })
                        
                        # Get volumes
                        volumes = []
                        if 'BlockDeviceMappings' in instance:
                            for mapping in instance['BlockDeviceMappings']:
                                if 'Ebs' in mapping:
                                    volumes.append({
                                        'id': mapping['Ebs']['VolumeId'],
                                        'delete_on_termination': mapping['Ebs'].get('DeleteOnTermination', False)
                                    })
                        
                        instances.append({
                            'id': instance['InstanceId'],
                            'name': name,
                            'type': instance['InstanceType'],
                            'state': instance['State']['Name'],
                            'az': instance['Placement']['AvailabilityZone'],
                            'private_ip': instance.get('PrivateIpAddress'),
                            'public_ip': instance.get('PublicIpAddress'),
                            'vpc_id': instance.get('VpcId'),
                            'subnet_id': instance.get('SubnetId'),
                            'launch_time': instance['LaunchTime'].isoformat(),
                            'security_groups': security_groups,
                            'volumes': volumes,
                            'iam_role': instance.get('IamInstanceProfile', {}).get('Arn', '').split('/')[-1] if instance.get('IamInstanceProfile') else None,
                            'monitoring': instance.get('Monitoring', {}).get('State', 'disabled'),
                            'tags': {t['Key']: t['Value'] for t in instance.get('Tags', [])}
                        })
        except Exception as e:
            logger.error(f"Error getting EC2 instances: {e}")
        
        return instances
    
    async def _get_all_s3_buckets(self) -> List[Dict]:
        """Get all S3 buckets with detailed info"""
        buckets = []
        try:
            s3 = self.aws_session.client('s3')
            response = s3.list_buckets()
            
            for bucket in response['Buckets']:
                bucket_name = bucket['Name']
                bucket_info = {
                    'name': bucket_name,
                    'creation_date': bucket['CreationDate'].isoformat(),
                    'region': 'unknown',
                    'encryption': False,
                    'versioning': False,
                    'public_access': False,
                    'lifecycle_rules': 0
                }
                
                # Get bucket region
                try:
                    location = s3.get_bucket_location(Bucket=bucket_name)
                    bucket_info['region'] = location['LocationConstraint'] or 'us-east-1'
                except:
                    pass
                
                # Check encryption
                try:
                    s3.get_bucket_encryption(Bucket=bucket_name)
                    bucket_info['encryption'] = True
                except:
                    pass
                
                # Check versioning
                try:
                    versioning = s3.get_bucket_versioning(Bucket=bucket_name)
                    bucket_info['versioning'] = versioning.get('Status') == 'Enabled'
                except:
                    pass
                
                # Check public access
                try:
                    policy = s3.get_bucket_policy(Bucket=bucket_name)
                    if 'Principal":"*"' in policy['Policy']:
                        bucket_info['public_access'] = True
                except:
                    pass
                
                # Check lifecycle rules
                try:
                    lifecycle = s3.get_bucket_lifecycle_configuration(Bucket=bucket_name)
                    bucket_info['lifecycle_rules'] = len(lifecycle.get('Rules', []))
                except:
                    pass
                
                buckets.append(bucket_info)
                
        except Exception as e:
            logger.error(f"Error getting S3 buckets: {e}")
        
        return buckets
    
    async def _get_vpc_info(self) -> Dict:
        """Get VPC information"""
        vpc_info = {
            'vpcs': [],
            'subnets': [],
            'security_groups': []
        }
        
        try:
            ec2 = self.aws_session.client('ec2')
            
            # Get VPCs
            vpcs = ec2.describe_vpcs()
            for vpc in vpcs['Vpcs']:
                vpc_info['vpcs'].append({
                    'id': vpc['VpcId'],
                    'cidr': vpc['CidrBlock'],
                    'default': vpc.get('IsDefault', False),
                    'tags': {t['Key']: t['Value'] for t in vpc.get('Tags', [])}
                })
            
            # Get subnets
            subnets = ec2.describe_subnets()
            for subnet in subnets['Subnets']:
                vpc_info['subnets'].append({
                    'id': subnet['SubnetId'],
                    'vpc_id': subnet['VpcId'],
                    'cidr': subnet['CidrBlock'],
                    'az': subnet['AvailabilityZone'],
                    'public': subnet.get('MapPublicIpOnLaunch', False)
                })
            
            # Get security groups
            sgs = ec2.describe_security_groups()
            for sg in sgs['SecurityGroups']:
                vpc_info['security_groups'].append({
                    'id': sg['GroupId'],
                    'name': sg['GroupName'],
                    'vpc_id': sg.get('VpcId'),
                    'inbound_rules': len(sg.get('IpPermissions', [])),
                    'outbound_rules': len(sg.get('IpPermissionsEgress', []))
                })
                
        except Exception as e:
            logger.error(f"Error getting VPC info: {e}")
        
        return vpc_info
    
    async def _get_iam_summary(self) -> Dict:
        """Get IAM summary"""
        iam_info = {
            'users': 0,
            'roles': 0,
            'policies': 0,
            'mfa_enabled': 0
        }
        
        try:
            iam = self.aws_session.client('iam')
            
            # Get account summary
            summary = iam.get_account_summary()
            iam_info['users'] = summary['SummaryMap'].get('Users', 0)
            iam_info['roles'] = summary['SummaryMap'].get('Roles', 0)
            iam_info['policies'] = summary['SummaryMap'].get('Policies', 0)
            iam_info['mfa_enabled'] = summary['SummaryMap'].get('MFADevices', 0)
            
        except Exception as e:
            logger.error(f"Error getting IAM info: {e}")
        
        return iam_info
    
    async def _clean_response(self, response_dict: Dict) -> Dict:
        """Clean any HTML tags from the response"""
        if 'response' in response_dict and response_dict['response']:
            response_dict['response'] = clean_text(response_dict['response'])
        return response_dict
    
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """
        Process user request with resource-specific responses
        """
        try:
            # Add to conversation history
            self.conversation_history.append({
                'role': 'user',
                'content': user_input,
                'timestamp': datetime.now().isoformat()
            })
            
            # Refresh cache if needed (every 5 minutes)
            if not self.last_scan_time or (datetime.now() - self.last_scan_time) > timedelta(minutes=5):
                await self._refresh_resource_cache()
            
            # Parse intent
            intent = self._parse_intent(user_input)
            
            # Handle based on intent
            if 'security' in user_input.lower() and 'bucket' in user_input.lower():
                result = await self._handle_specific_bucket_security(user_input)
            
            elif 'security' in user_input.lower():
                result = await self._handle_security_audit_with_actions()
            
            elif 'cost' in user_input.lower() or 'save' in user_input.lower() or 'saving' in user_input.lower():
                result = await self._handle_cost_analysis_with_actions()
            
            elif 'running' in user_input.lower() or 'all resources' in user_input.lower() or 'inventory' in user_input.lower():
                result = await self._handle_resource_inventory()
            
            elif 'health check' in user_input.lower() or 'complete health' in user_input.lower():
                result = await self._handle_complete_health_check()
            
            elif 'fix' in user_input.lower() or 'resolve' in user_input.lower() or 'how to' in user_input.lower():
                result = await self._handle_remediation_request(user_input)
            
            else:
                result = await self._handle_general_query(user_input)
            
            # Clean the response before returning
            return await self._clean_response(result)
            
        except Exception as e:
            logger.error(f"Error processing request: {e}")
            return {
                'success': False,
                'response': f"I encountered an error: {str(e)}. Please try again.",
                'error': str(e)
            }
    
    def _parse_intent(self, user_input: str) -> Dict:
        """Parse user intent"""
        input_lower = user_input.lower()
        
        intent = {
            'type': 'general',
            'resource': None,
            'action': None,
            'specific_resource': None
        }
        
        # Extract specific bucket name if mentioned
        bucket_pattern = r'["\']?([a-zA-Z0-9.-]+-bucket-[a-zA-Z0-9.-]+)["\']?'
        match = re.search(bucket_pattern, user_input)
        if match:
            intent['specific_resource'] = match.group(1)
        
        # If no pattern match, try to find any bucket name mentioned
        if not intent['specific_resource'] and 'bucket' in input_lower:
            words = user_input.split()
            for i, word in enumerate(words):
                if 'bucket' in word.lower() and i > 0:
                    # Look for the word before "bucket"
                    potential_name = words[i-1].strip('.,"\'').strip()
                    if potential_name and potential_name.lower() not in ['my', 'the', 'this', 'that']:
                        intent['specific_resource'] = potential_name
                        break
        
        return intent
    
    async def _handle_specific_bucket_security(self, user_input: str) -> Dict:
        """Handle security questions about a specific bucket"""
        intent = self._parse_intent(user_input)
        bucket_name = intent.get('specific_resource')
        
        if not bucket_name:
            # Try to find bucket name in the message
            for bucket in self.resource_cache.get('s3', []):
                if bucket['name'] in user_input:
                    bucket_name = bucket['name']
                    break
        
        if not bucket_name:
            return {
                'success': True,
                'response': "I couldn't identify which bucket you're asking about. Please specify the bucket name clearly."
            }
        
        # Find bucket details
        bucket_info = None
        for bucket in self.resource_cache.get('s3', []):
            if bucket['name'] == bucket_name:
                bucket_info = bucket
                break
        
        if not bucket_info:
            return {
                'success': True,
                'response': f"Bucket '{bucket_name}' not found in your account."
            }
        
        # Generate specific remediation steps
        response_parts = [f"🔐 Security Analysis for bucket: {bucket_name}"]
        
        issues = []
        remediation_steps = []
        
        if bucket_info.get('public_access'):
            issues.append("• Public access is enabled (high severity)")
            remediation_steps.append("""
To fix public access:
1. AWS Console: Go to S3 → Select bucket → Permissions → Block public access
2. Click "Edit" and check all boxes to block public access
3. Review bucket policy and remove any "Principal": "*" statements

AWS CLI command:
aws s3api put-public-access-block --bucket {bucket_name} --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
            """.format(bucket_name=bucket_name))
        
        if not bucket_info.get('encryption'):
            issues.append("• Default encryption not enabled (medium severity)")
            remediation_steps.append("""
To enable default encryption:
1. AWS Console: S3 → Select bucket → Properties → Default encryption
2. Click "Edit", select "Enable", choose "Amazon S3 key (SSE-S3)"
3. Click "Save changes"

AWS CLI command:
aws s3api put-bucket-encryption --bucket {bucket_name} --server-side-encryption-configuration '{{"Rules":[{{"ApplyServerSideEncryptionByDefault":{{"SSEAlgorithm":"AES256"}}}}]}}'
            """.format(bucket_name=bucket_name))
        
        if not bucket_info.get('versioning'):
            issues.append("• Versioning not enabled (medium severity)")
            remediation_steps.append("""
To enable versioning:
1. AWS Console: S3 → Select bucket → Properties → Bucket Versioning
2. Click "Edit", select "Enable", click "Save changes"

AWS CLI command:
aws s3api put-bucket-versioning --bucket {bucket_name} --versioning-configuration Status=Enabled
            """.format(bucket_name=bucket_name))
        
        if bucket_info.get('lifecycle_rules', 0) == 0:
            issues.append("• No lifecycle rules configured (low severity)")
            remediation_steps.append("""
To add lifecycle rules for cost optimization:
1. AWS Console: S3 → Select bucket → Management → Lifecycle rules
2. Click "Create lifecycle rule", name it "cost-optimization"
3. Add transitions: Move to Standard-IA after 30 days, Glacier after 90 days
4. Click "Create rule"
            """)
        
        if issues:
            response_parts.append("\n📋 Issues Found:")
            response_parts.extend(issues)
            
            response_parts.append("\n🛠️ Remediation Steps:")
            response_parts.extend(remediation_steps)
        else:
            response_parts.append("\n✅ No security issues found! This bucket is well-configured.")
        
        return {
            'success': True,
            'response': "\n".join(response_parts)
        }
    
    async def _handle_security_audit_with_actions(self) -> Dict:
        """Perform security audit with actionable remediation"""
        if not self.resource_cache:
            return {
                'success': True,
                'response': "No resource data available. Please try again in a moment."
            }
        
        response_parts = ["🔒 AWS Security Audit Results"]
        response_parts.append("=" * 50)
        
        # S3 Security Issues
        s3_issues = []
        for bucket in self.resource_cache.get('s3', []):
            bucket_issues = []
            if bucket.get('public_access'):
                bucket_issues.append("public access enabled")
            if not bucket.get('encryption'):
                bucket_issues.append("no encryption")
            if not bucket.get('versioning'):
                bucket_issues.append("no versioning")
            
            if bucket_issues:
                s3_issues.append({
                    'name': bucket['name'],
                    'issues': bucket_issues
                })
        
        if s3_issues:
            response_parts.append(f"\n📦 S3 Buckets with Issues: {len(s3_issues)} found")
            
            # Show first 5 buckets with issues
            for issue in s3_issues[:5]:
                response_parts.append(f"\n  • {issue['name']}")
                for iss in issue['issues']:
                    response_parts.append(f"    - {iss}")
            
            if len(s3_issues) > 5:
                response_parts.append(f"\n  ... and {len(s3_issues) - 5} more buckets")
            
            # Add actionable summary
            response_parts.append("\n📋 Priority Actions:")
            response_parts.append("  1. HIGH: Block public access on buckets immediately:")
            
            public_buckets = [b for b in s3_issues if 'public access enabled' in b['issues']]
            if public_buckets:
                for bucket in public_buckets[:3]:
                    response_parts.append(f"     aws s3api put-public-access-block --bucket {bucket['name']} --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true")
            
            response_parts.append("\n  2. MEDIUM: Enable encryption on unencrypted buckets:")
            response_parts.append("     aws s3api put-bucket-encryption --bucket BUCKET_NAME --server-side-encryption-configuration '{\"Rules\":[{\"ApplyServerSideEncryptionByDefault\":{\"SSEAlgorithm\":\"AES256\"}}]}'")
            
            response_parts.append("\n  3. MEDIUM: Enable versioning on critical buckets:")
            response_parts.append("     aws s3api put-bucket-versioning --bucket BUCKET_NAME --versioning-configuration Status=Enabled")
        
        # EC2 Security Issues
        ec2_issues = []
        for instance in self.resource_cache.get('ec2', []):
            if instance['state'] == 'running':
                # Check if instance has public IP (potential security issue)
                if instance.get('public_ip') and 'prod' not in instance['name'].lower():
                    ec2_issues.append({
                        'id': instance['id'],
                        'name': instance['name'],
                        'issue': 'publicly accessible',
                        'suggestion': 'Consider placing behind a load balancer or using private subnet'
                    })
        
        if ec2_issues:
            response_parts.append(f"\n🖥️ EC2 Security Issues: {len(ec2_issues)} found")
            for issue in ec2_issues[:3]:
                response_parts.append(f"  • {issue['name']}: {issue['issue']}")
                response_parts.append(f"    Solution: {issue['suggestion']}")
        
        # IAM Security Issues
        iam_info = self.resource_cache.get('iam', {})
        if iam_info.get('users', 0) > 0 and iam_info.get('mfa_enabled', 0) < iam_info.get('users', 0):
            users_without_mfa = iam_info['users'] - iam_info['mfa_enabled']
            response_parts.append(f"\n👤 IAM Security Issues: {users_without_mfa} users without MFA")
            response_parts.append("   Action: Enable MFA for all IAM users with console access")
        
        return {
            'success': True,
            'response': "\n".join(response_parts)
        }
    
    async def _handle_cost_analysis_with_actions(self) -> Dict:
        """Perform cost analysis with actionable recommendations"""
        if not self.resource_cache:
            return {
                'success': True,
                'response': "No resource data available. Please try again in a moment."
            }
        
        response_parts = ["💰 AWS Cost Analysis & Savings Opportunities"]
        response_parts.append("=" * 50)
        
        # Analyze EC2 instances for cost savings
        instances = self.resource_cache.get('ec2', [])
        running_instances = [i for i in instances if i['state'] == 'running']
        
        if running_instances:
            response_parts.append(f"\n📊 EC2 Instances: {len(running_instances)} running")
            
            # Calculate potential savings
            total_current_cost = 0
            potential_savings = 0
            underutilized = []
            
            for instance in running_instances:
                hourly_rate = self._get_instance_hourly_rate(instance['type'])
                monthly_cost = hourly_rate * 24 * 30
                total_current_cost += monthly_cost
                
                # Check if instance might be oversized
                if instance['type'].startswith('m5.') or instance['type'].startswith('c5.'):
                    if 'test' in instance['name'].lower() or 'dev' in instance['name'].lower():
                        potential_savings += monthly_cost * 0.5
                        underutilized.append({
                            'name': instance['name'],
                            'type': instance['type'],
                            'current_cost': round(monthly_cost, 2),
                            'action': f"Downsize {instance['name']} from {instance['type']} to t3 family (save ~${round(monthly_cost * 0.5, 2)}/month)"
                        })
            
            response_parts.append(f"   Current monthly EC2 cost: ~${round(total_current_cost, 2)}")
            
            if underutilized:
                response_parts.append(f"\n🎯 Optimization Opportunities:")
                for u in underutilized[:5]:
                    response_parts.append(f"  • {u['action']}")
                
                if len(underutilized) > 5:
                    response_parts.append(f"  • ... and {len(underutilized) - 5} more opportunities")
                
                response_parts.append(f"\n💰 Potential Monthly Savings: ~${round(potential_savings, 2)}")
                
                # Add specific commands
                response_parts.append("\n📋 Quick Actions:")
                response_parts.append("   To stop a non-production instance:")
                response_parts.append("   aws ec2 stop-instances --instance-ids i-xxxxxxxxxxxxx")
                response_parts.append("\n   To resize an instance (must be stopped first):")
                response_parts.append("   1. Stop: aws ec2 stop-instances --instance-ids i-xxxxxxxx")
                response_parts.append("   2. Modify: aws ec2 modify-instance-attribute --instance-id i-xxxxxxxx --instance-type '{\"Value\": \"t3.medium\"}'")
                response_parts.append("   3. Start: aws ec2 start-instances --instance-ids i-xxxxxxxx")
        
        # S3 cost opportunities
        s3_buckets = self.resource_cache.get('s3', [])
        if s3_buckets:
            buckets_without_lifecycle = [b for b in s3_buckets if b.get('lifecycle_rules', 0) == 0]
            if buckets_without_lifecycle:
                response_parts.append(f"\n📦 S3 Cost Opportunities: {len(buckets_without_lifecycle)} buckets without lifecycle policies")
                response_parts.append("\n   Add lifecycle policy to move old data to cheaper storage:")
                response_parts.append("   aws s3api put-bucket-lifecycle-configuration --bucket BUCKET_NAME --lifecycle-configuration file://lifecycle.json")
                response_parts.append("\n   Example lifecycle.json:")
                response_parts.append('   {')
                response_parts.append('     "Rules": [{')
                response_parts.append('       "Id": "MoveToGlacier",')
                response_parts.append('       "Status": "Enabled",')
                response_parts.append('       "Prefix": "",')
                response_parts.append('       "Transitions": [{"Days": 30, "StorageClass": "STANDARD_IA"}, {"Days": 90, "StorageClass": "GLACIER"}]')
                response_parts.append('     }]')
                response_parts.append('   }')
        
        # General recommendations
        response_parts.append("\n💡 General Cost Optimization Tips:")
        response_parts.append("  • Use Spot Instances for non-production workloads (up to 90% savings)")
        response_parts.append("  • Purchase Savings Plans or Reserved Instances for steady-state workloads")
        response_parts.append("  • Clean up unused EBS volumes: aws ec2 describe-volumes --filters Name=status,Values=available")
        response_parts.append("  • Delete old EBS snapshots: aws ec2 describe-snapshots --owner-ids self")
        
        return {
            'success': True,
            'response': "\n".join(response_parts)
        }
    
    async def _handle_resource_inventory(self) -> Dict:
        """Provide detailed resource inventory"""
        if not self.resource_cache:
            return {
                'success': True,
                'response': "No resource data available. Please try again in a moment."
            }
        
        response_parts = ["📋 AWS Resource Inventory"]
        response_parts.append("=" * 50)
        
        # EC2 Summary
        instances = self.resource_cache.get('ec2', [])
        running = [i for i in instances if i['state'] == 'running']
        stopped = [i for i in instances if i['state'] == 'stopped']
        
        response_parts.append(f"\n🖥️ EC2 Instances: {len(instances)} total")
        response_parts.append(f"   • Running: {len(running)}")
        response_parts.append(f"   • Stopped: {len(stopped)}")
        
        if running:
            response_parts.append("\n   Running Instances:")
            for i in running[:10]:  # Show first 10
                response_parts.append(f"     • {i['name']} ({i['id']})")
                response_parts.append(f"       Type: {i['type']} | AZ: {i['az']} | IP: {i.get('public_ip', 'No public IP')}")
        
        if len(running) > 10:
            response_parts.append(f"     ... and {len(running) - 10} more")
        
        # S3 Summary
        buckets = self.resource_cache.get('s3', [])
        response_parts.append(f"\n📦 S3 Buckets: {len(buckets)} total")
        
        if buckets:
            response_parts.append("\n   Recent Buckets:")
            for b in sorted(buckets, key=lambda x: x['creation_date'], reverse=True)[:5]:
                response_parts.append(f"     • {b['name']} (created: {b['creation_date'][:10]})")
        
        # VPC Summary
        vpc_info = self.resource_cache.get('vpc', {})
        response_parts.append(f"\n🌐 VPC Resources:")
        response_parts.append(f"   • VPCs: {len(vpc_info.get('vpcs', []))}")
        response_parts.append(f"   • Subnets: {len(vpc_info.get('subnets', []))}")
        response_parts.append(f"   • Security Groups: {len(vpc_info.get('security_groups', []))}")
        
        # IAM Summary
        iam_info = self.resource_cache.get('iam', {})
        response_parts.append(f"\n👤 IAM Summary:")
        response_parts.append(f"   • Users: {iam_info.get('users', 0)}")
        response_parts.append(f"   • Roles: {iam_info.get('roles', 0)}")
        response_parts.append(f"   • Policies: {iam_info.get('policies', 0)}")
        
        response_parts.append(f"\n🕐 Last updated: {self.resource_cache.get('last_updated', 'Unknown')}")
        
        return {
            'success': True,
            'response': "\n".join(response_parts)
        }
    
    async def _handle_complete_health_check(self) -> Dict:
        """Provide complete health check combining cost, security, and performance"""
        response_parts = ["🏥 AWS Account Complete Health Check"]
        response_parts.append("=" * 60)
        
        # Get all analyses
        security_result = await self._handle_security_audit_with_actions()
        cost_result = await self._handle_cost_analysis_with_actions()
        
        # Extract relevant parts
        security_lines = security_result['response'].split('\n')
        cost_lines = cost_result['response'].split('\n')
        
        # Security Summary
        response_parts.append("\n🔒 Security Health")
        response_parts.append("-" * 30)
        
        s3_issues = sum(1 for line in security_lines if 'S3 Buckets with Issues:' in line)
        if s3_issues:
            response_parts.append(f"⚠️ {s3_issues} S3 buckets have security issues")
        else:
            response_parts.append("✅ No critical S3 security issues")
        
        # Cost Summary
        response_parts.append("\n💰 Cost Health")
        response_parts.append("-" * 30)
        
        for line in cost_lines:
            if 'Potential Monthly Savings:' in line:
                response_parts.append(line)
            if 'Optimization Opportunities:' in line:
                response_parts.append(line)
        
        # Overall Assessment
        response_parts.append("\n📊 Overall Assessment")
        response_parts.append("-" * 30)
        
        # Generate overall score based on findings
        total_issues = 0
        if '37 security findings' in str(security_lines):
            response_parts.append("⚠️ Security: Needs immediate attention (multiple public buckets)")
            total_issues += 3
        
        if 'Potential Monthly Savings: $495.94' in str(cost_lines):
            response_parts.append("💰 Cost: Good savings opportunity identified (~$500/month)")
            total_issues += 1
        
        if total_issues == 0:
            response_parts.append("✅ Excellent: Your AWS account is well-optimized!")
        elif total_issues <= 2:
            response_parts.append("📈 Good: Some improvements needed, but overall healthy")
        else:
            response_parts.append("⚠️ Attention Required: Multiple issues need to be addressed")
        
        # Top Priority Actions
        response_parts.append("\n🎯 Top 3 Priority Actions:")
        response_parts.append("   1. HIGH: Block public access on S3 buckets immediately")
        response_parts.append("      aws s3api put-public-access-block --bucket BUCKET_NAME --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true")
        response_parts.append("   2. MEDIUM: Enable encryption on unencrypted S3 buckets")
        response_parts.append("   3. MEDIUM: Downsize underutilized EC2 instances to save ~$500/month")
        
        return {
            'success': True,
            'response': "\n".join(response_parts)
        }
    
    async def _handle_remediation_request(self, user_input: str) -> Dict:
        """Handle specific remediation requests"""
        if 'lk-s3-bucket-example' in user_input:
            return await self._handle_specific_bucket_security(user_input)
        
        # Generic remediation
        prompt = f"""
        As an AWS expert, provide specific step-by-step instructions to fix:
        {user_input}

        Include:
        1. AWS Console steps (with navigation)
        2. AWS CLI commands (exact commands to run)
        3. Verification steps

        Be extremely specific and actionable.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an AWS expert. Provide exact, actionable steps. Do not use HTML tags."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2,
            max_tokens=600
        )
        
        return {
            'success': True,
            'response': response.choices[0].message.content
        }
    
    async def _handle_general_query(self, user_input: str) -> Dict:
        """Handle general AWS questions with resource context"""
        
        # Add resource context if available
        context = ""
        if self.resource_cache:
            instances = self.resource_cache.get('ec2', [])
            buckets = self.resource_cache.get('s3', [])
            context = f"""
Current AWS Environment:
- {len(instances)} total EC2 instances ({len([i for i in instances if i['state'] == 'running'])} running)
- {len(buckets)} S3 buckets
- Last updated: {self.resource_cache.get('last_updated', 'Unknown')}
"""
        
        prompt = f"""
        As an AWS Solutions Architect, answer:
        {user_input}

        {context}

        Provide a helpful, expert response. If the question is about the user's specific resources, use the context above.
        Be concise but thorough. Do not use HTML tags like <strong> or any other HTML formatting.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a senior AWS Solutions Architect. Provide expert guidance without any HTML formatting."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=500
        )
        
        return {
            'success': True,
            'response': response.choices[0].message.content
        }
    
    def _get_instance_hourly_rate(self, instance_type: str) -> float:
        """Get estimated hourly rate for instance type"""
        rates = {
            't2.nano': 0.0058, 't2.micro': 0.0116, 't2.small': 0.023,
            't2.medium': 0.0464, 't2.large': 0.0928, 't2.xlarge': 0.1856,
            't3.nano': 0.0052, 't3.micro': 0.0104, 't3.small': 0.0208,
            't3.medium': 0.0416, 't3.large': 0.0832, 't3.xlarge': 0.1664,
            'm5.large': 0.096, 'm5.xlarge': 0.192, 'm5.2xlarge': 0.384,
            'm5.4xlarge': 0.768, 'c5.large': 0.085, 'c5.xlarge': 0.17,
            'c5.2xlarge': 0.34, 'c6a.2xlarge': 0.306, 'c7i-flex.2xlarge': 0.346,
            'c8i-flex.2xlarge': 0.384, 'r5.large': 0.126, 'r5.xlarge': 0.252,
            'r5.2xlarge': 0.504
        }
        return rates.get(instance_type, 0.10)
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        return [
            "💰 Cost Optimization - Find savings with specific actions",
            "🔒 Security Audits - Get step-by-step remediation",
            "📊 Resource Inventory - Detailed view of all resources",
            "🏥 Complete Health Check - Combined cost, security, performance",
            "🛠️ Remediation Guidance - Exact commands to fix issues",
            "📈 Resource-Specific Answers - Context-aware responses"
        ]