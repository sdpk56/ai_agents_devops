from typing import Dict, Any, List, Optional
import json
import boto3
import logging
import re
from datetime import datetime, timedelta
from botocore.exceptions import ClientError, NoCredentialsError
from openai import AsyncOpenAI
from app.config import settings

logger = logging.getLogger(__name__)


def make_aware(dt):
    """Convert naive datetime to aware datetime (UTC)"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return dt


class EnhancedAWSAgent:
    """
    Enhanced AWS Solutions Architect Agent with real AWS integration
    Provides expert-level AWS guidance with actual resource data
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.aws_session = None
        self.account_id = None
        self.region = settings.AWS_DEFAULT_REGION or 'us-east-1'
        self.conversation_history = []
        self.resource_cache = {}
        self.last_scan_time = None
        self.aws_configured = False
        
        # Initialize AWS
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
                self.aws_configured = True
                
                logger.info(f"✅ Connected to AWS Account: {self.account_id}")
                
                # Initial cache refresh
                self._refresh_resource_cache(force=True)
        except Exception as e:
            logger.error(f"AWS initialization failed: {e}")
            self.aws_configured = False
    
    def _should_refresh_cache(self, force: bool = False) -> bool:
        """Determine if cache should be refreshed"""
        if force:
            return True
        if not self.last_scan_time:
            return True
        # Refresh if older than 30 seconds (changed from 5 minutes for real-time feel)
        return (datetime.now() - self.last_scan_time) > timedelta(seconds=30)
    
    def _refresh_resource_cache(self, force: bool = False):
        """Refresh the resource cache with current AWS data"""
        if not self.aws_configured:
            logger.warning("AWS not configured, cannot refresh cache")
            return
        
        if not self._should_refresh_cache(force):
            logger.info("Using cached data (last refreshed: %s)", self.last_scan_time)
            return
        
        try:
            logger.info("🔄 Refreshing AWS resource cache...")
            
            # Get fresh data
            ec2_instances = self._get_all_ec2_instances()
            s3_buckets = self._get_all_s3_buckets()
            vpc_info = self._get_vpc_info()
            iam_summary = self._get_iam_summary()
            
            self.resource_cache = {
                'ec2': ec2_instances,
                's3': s3_buckets,
                'vpc': vpc_info,
                'iam': iam_summary,
                'last_updated': datetime.now().isoformat()
            }
            self.last_scan_time = datetime.now()
            
            logger.info(f"✅ Cache refreshed: {len(ec2_instances)} EC2 instances, {len(s3_buckets)} S3 buckets")
            
        except Exception as e:
            logger.error(f"Failed to refresh cache: {e}")
    
    def _get_all_ec2_instances(self) -> List[Dict]:
        """Get all EC2 instances with detailed info (LIVE DATA)"""
        instances = []
        try:
            ec2 = self.aws_session.client('ec2', region_name=self.region)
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
                        
                        # Calculate monthly cost
                        hourly_rate = self._get_instance_hourly_rate(instance['InstanceType'])
                        monthly_cost = 0
                        if instance['State']['Name'] == 'running':
                            monthly_cost = hourly_rate * 24 * 30
                        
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
                            'monthly_cost': round(monthly_cost, 2),
                            'tags': {t['Key']: t['Value'] for t in instance.get('Tags', [])}
                        })
        except Exception as e:
            logger.error(f"Error getting EC2 instances: {e}")
        
        return instances
    
    def _get_all_s3_buckets(self) -> List[Dict]:
        """Get all S3 buckets with detailed info (LIVE DATA)"""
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
    
    def _get_vpc_info(self) -> Dict:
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
    
    def _get_iam_summary(self) -> Dict:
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
    
    def _get_instance_hourly_rate(self, instance_type: str) -> float:
        """Get estimated hourly rate for instance type"""
        rates = {
            't2.nano': 0.0058, 't2.micro': 0.0116, 't2.small': 0.023,
            't2.medium': 0.0464, 't2.large': 0.0928, 't2.xlarge': 0.1856,
            't2.2xlarge': 0.3712,
            't3.nano': 0.0052, 't3.micro': 0.0104, 't3.small': 0.0208,
            't3.medium': 0.0416, 't3.large': 0.0832, 't3.xlarge': 0.1664,
            't3.2xlarge': 0.3328,
            'm4.large': 0.096, 'm4.xlarge': 0.192, 'm4.2xlarge': 0.384,
            'm4.4xlarge': 0.768, 'm4.10xlarge': 1.92, 'm4.16xlarge': 3.072,
            'm5.large': 0.096, 'm5.xlarge': 0.192, 'm5.2xlarge': 0.384,
            'm5.4xlarge': 0.768, 'm5.8xlarge': 1.536, 'm5.12xlarge': 2.304,
            'm5.16xlarge': 3.072, 'm5.24xlarge': 4.608,
            'c4.large': 0.10, 'c4.xlarge': 0.199, 'c4.2xlarge': 0.398,
            'c4.4xlarge': 0.796, 'c4.8xlarge': 1.591,
            'c5.large': 0.085, 'c5.xlarge': 0.17, 'c5.2xlarge': 0.34,
            'c5.4xlarge': 0.68, 'c5.9xlarge': 1.53, 'c5.12xlarge': 2.04,
            'r4.large': 0.133, 'r4.xlarge': 0.266, 'r4.2xlarge': 0.532,
            'r4.4xlarge': 1.064, 'r4.8xlarge': 2.128, 'r4.16xlarge': 4.256,
            'r5.large': 0.126, 'r5.xlarge': 0.252, 'r5.2xlarge': 0.504,
            'r5.4xlarge': 1.008, 'r5.8xlarge': 2.016, 'r5.12xlarge': 3.024,
            'r5.16xlarge': 4.032, 'r5.24xlarge': 6.048
        }
        return rates.get(instance_type, 0.10)
    
    def _parse_intent(self, user_input: str) -> Dict:
        """Parse user intent"""
        input_lower = user_input.lower()
        
        intent = {
            'service': None,
            'action': 'general',
            'details': {},
            'force_refresh': 'refresh' in input_lower or 'update' in input_lower or 'fresh' in input_lower
        }
        
        # Detect service
        if any(word in input_lower for word in ['ec2', 'instance', 'instances']):
            intent['service'] = 'ec2'
        elif any(word in input_lower for word in ['s3', 'bucket', 'buckets']):
            intent['service'] = 's3'
        elif any(word in input_lower for word in ['lambda', 'function']):
            intent['service'] = 'lambda'
        elif any(word in input_lower for word in ['vpc', 'network']):
            intent['service'] = 'vpc'
        elif any(word in input_lower for word in ['iam', 'role', 'user', 'policy']):
            intent['service'] = 'iam'
        
        # Detect action
        if any(word in input_lower for word in ['list', 'show', 'get', 'describe', 'display', 'view']):
            intent['action'] = 'list'
        elif any(word in input_lower for word in ['analyze', 'usage', 'metrics']):
            intent['action'] = 'analyze'
        elif any(word in input_lower for word in ['cost', 'price', 'optimize', 'save', 'saving']):
            intent['action'] = 'cost'
        elif any(word in input_lower for word in ['security', 'secure', 'audit']):
            intent['action'] = 'security'
        elif any(word in input_lower for word in ['architecture', 'design']):
            intent['action'] = 'architecture'
        elif any(word in input_lower for word in ['health', 'check']):
            intent['action'] = 'health'
        
        # Extract region
        region_match = re.search(r'us-east-1|us-east-2|us-west-1|us-west-2|eu-west-1|eu-central-1|ap-southeast-1|ap-northeast-1', input_lower)
        if region_match:
            intent['details']['region'] = region_match.group(0)
        
        return intent
    
    async def _handle_ec2_list(self, details: Dict) -> Dict:
        """List EC2 instances - with option to force refresh"""
        force_refresh = details.get('force_refresh', False)
        
        # Refresh if forced or needed
        if force_refresh:
            logger.info("🔄 Force refreshing EC2 data...")
            self._refresh_resource_cache(force=True)
        else:
            self._refresh_resource_cache(force=False)
        
        instances = self.resource_cache.get('ec2', [])
        region = details.get('region', self.region)
        last_updated = self.resource_cache.get('last_updated', 'Unknown')
        
        if not instances:
            return {
                'success': True,
                'response': "No EC2 instances found in your account.",
                'type': 'ec2_list',
                'data': []
            }
        
        # Calculate totals
        running = [i for i in instances if i['state'] == 'running']
        stopped = [i for i in instances if i['state'] == 'stopped']
        total_cost = sum(i.get('monthly_cost', 0) for i in running)
        
        # Build response with cache info
        response_parts = [
            f"📊 **EC2 Instances in {region}**",
            f"Total: {len(instances)} | Running: {len(running)} | Stopped: {len(stopped)}",
            f"Estimated monthly cost (running): ${round(total_cost, 2)}",
            f"📅 Data as of: {last_updated[:19]}",
            f"{'🔄 Fresh data' if force_refresh else '⚡ Cached data (30s TTL)'}\n"
        ]
        
        for i in instances[:20]:
            status_icon = "🟢" if i['state'] == 'running' else "🔴"
            cost_info = f" (${i['monthly_cost']}/month)" if i['state'] == 'running' else ""
            response_parts.append(f"{status_icon} **{i['name']}** ({i['id']}){cost_info}")
            response_parts.append(f"   Type: {i['type']} | AZ: {i['az']} | Launched: {i['launch_time'][:10]}")
            if i.get('public_ip'):
                response_parts.append(f"   Public IP: {i['public_ip']}")
            response_parts.append("")
        
        if len(instances) > 20:
            response_parts.append(f"... and {len(instances) - 20} more instances")
        
        return {
            'success': True,
            'response': "\n".join(response_parts),
            'type': 'ec2_list',
            'data': instances,
            'total': len(instances),
            'running': len(running),
            'stopped': len(stopped),
            'monthly_cost': round(total_cost, 2),
            'cached': not force_refresh,
            'last_updated': last_updated
        }
    
    async def _handle_s3_list(self, details: Dict) -> Dict:
        """List S3 buckets - with option to force refresh"""
        force_refresh = details.get('force_refresh', False)
        
        if force_refresh:
            logger.info("🔄 Force refreshing S3 data...")
            self._refresh_resource_cache(force=True)
        else:
            self._refresh_resource_cache(force=False)
        
        buckets = self.resource_cache.get('s3', [])
        last_updated = self.resource_cache.get('last_updated', 'Unknown')
        
        if not buckets:
            return {
                'success': True,
                'response': "No S3 buckets found in your account.",
                'type': 's3_list',
                'data': []
            }
        
        response_parts = [
            f"📦 **S3 Buckets** (Total: {len(buckets)})",
            f"📅 Data as of: {last_updated[:19]}",
            f"{'🔄 Fresh data' if force_refresh else '⚡ Cached data (30s TTL)'}\n"
        ]
        
        for b in buckets[:20]:
            response_parts.append(f"📁 **{b['name']}**")
            response_parts.append(f"   Region: {b['region']} | Created: {b['creation_date'][:10]}")
            if b.get('public_access'):
                response_parts.append(f"   ⚠️  Public access detected!")
            if not b.get('encryption'):
                response_parts.append(f"   ⚠️  No encryption enabled")
            response_parts.append("")
        
        if len(buckets) > 20:
            response_parts.append(f"... and {len(buckets) - 20} more buckets")
        
        return {
            'success': True,
            'response': "\n".join(response_parts),
            'type': 's3_list',
            'data': buckets,
            'total': len(buckets),
            'cached': not force_refresh,
            'last_updated': last_updated
        }
    
    async def _handle_analyze_ec2(self, details: Dict) -> Dict:
        """Analyze EC2 usage patterns"""
        force_refresh = details.get('force_refresh', False)
        
        if force_refresh:
            self._refresh_resource_cache(force=True)
        else:
            self._refresh_resource_cache(force=False)
        
        instances = self.resource_cache.get('ec2', [])
        running = [i for i in instances if i['state'] == 'running']
        last_updated = self.resource_cache.get('last_updated', 'Unknown')
        
        # Simple heuristic for underutilized instances
        underutilized = []
        for i in running:
            if i['type'].startswith('t2.') or i['type'].startswith('t3.'):
                if 'test' in i['name'].lower() or 'dev' in i['name'].lower():
                    underutilized.append(i)
        
        response_parts = [
            "📊 **EC2 Usage Analysis**",
            f"Total running instances: {len(running)}",
            f"Potential underutilized: {len(underutilized)}",
            f"📅 Data as of: {last_updated[:19]}\n"
        ]
        
        if underutilized:
            response_parts.append("🔻 **Underutilized Instances:**")
            for i in underutilized[:10]:
                response_parts.append(f"   • {i['name']} ({i['type']}) - Consider downsizing")
        
        response_parts.append("\n📋 **Recommendations:**")
        response_parts.append("   • Review instances with low CPU usage (<10%) for downsizing")
        response_parts.append("   • Consider using Spot Instances for non-production workloads")
        
        return {
            'success': True,
            'response': "\n".join(response_parts),
            'type': 'ec2_analysis'
        }
    
    async def _handle_cost_analysis(self, details: Dict) -> Dict:
        """Analyze AWS costs"""
        force_refresh = details.get('force_refresh', False)
        
        if force_refresh:
            self._refresh_resource_cache(force=True)
        else:
            self._refresh_resource_cache(force=False)
        
        instances = self.resource_cache.get('ec2', [])
        running = [i for i in instances if i['state'] == 'running']
        total_cost = sum(i.get('monthly_cost', 0) for i in running)
        last_updated = self.resource_cache.get('last_updated', 'Unknown')
        
        # Find potential savings
        potential_savings = 0
        savings_opportunities = []
        
        for i in running:
            if i['type'].startswith('m5.') or i['type'].startswith('c5.'):
                if 'test' in i['name'].lower() or 'dev' in i['name'].lower():
                    potential_savings += i['monthly_cost'] * 0.5
                    savings_opportunities.append({
                        'name': i['name'],
                        'type': i['type'],
                        'current_cost': i['monthly_cost']
                    })
        
        response_parts = [
            "💰 **AWS Cost Analysis**",
            f"Current monthly EC2 cost: ${round(total_cost, 2)}",
            f"Potential monthly savings: ${round(potential_savings, 2)}",
            f"📅 Data as of: {last_updated[:19]}\n"
        ]
        
        if savings_opportunities:
            response_parts.append("🎯 **Optimization Opportunities:**")
            for opp in savings_opportunities[:5]:
                response_parts.append(f"   • {opp['name']}: Downsize from {opp['type']} (save ~${round(opp['current_cost'] * 0.5, 2)}/month)")
        
        response_parts.append("\n💡 **Cost Optimization Tips:**")
        response_parts.append("   • Use Spot Instances for non-production workloads (up to 90% savings)")
        response_parts.append("   • Purchase Savings Plans or Reserved Instances for steady-state workloads")
        response_parts.append("   • Clean up unused EBS volumes and snapshots")
        
        return {
            'success': True,
            'response': "\n".join(response_parts),
            'type': 'cost_analysis'
        }
    
    async def _handle_security_audit(self, details: Dict) -> Dict:
        """Perform security audit"""
        force_refresh = details.get('force_refresh', False)
        
        if force_refresh:
            self._refresh_resource_cache(force=True)
        else:
            self._refresh_resource_cache(force=False)
        
        s3_buckets = self.resource_cache.get('s3', [])
        last_updated = self.resource_cache.get('last_updated', 'Unknown')
        
        # Find security issues
        public_buckets = [b for b in s3_buckets if b.get('public_access')]
        unencrypted_buckets = [b for b in s3_buckets if not b.get('encryption')]
        no_versioning = [b for b in s3_buckets if not b.get('versioning')]
        
        response_parts = [
            "🔒 **Security Audit Results**",
            f"📅 Data as of: {last_updated[:19]}\n"
        ]
        
        if public_buckets:
            response_parts.append(f"⚠️ **Public S3 Buckets:** {len(public_buckets)} found")
            for b in public_buckets[:5]:
                response_parts.append(f"   • {b['name']} - Public access enabled")
        
        if unencrypted_buckets:
            response_parts.append(f"\n🔓 **Unencrypted Buckets:** {len(unencrypted_buckets)} found")
            for b in unencrypted_buckets[:5]:
                response_parts.append(f"   • {b['name']} - No default encryption")
        
        if no_versioning:
            response_parts.append(f"\n📄 **Versioning Not Enabled:** {len(no_versioning)} found")
            for b in no_versioning[:5]:
                response_parts.append(f"   • {b['name']} - Enable versioning for data protection")
        
        if not public_buckets and not unencrypted_buckets:
            response_parts.append("✅ No critical security issues found!")
        
        response_parts.append("\n📋 **Security Recommendations:**")
        response_parts.append("   • Enable S3 bucket encryption by default")
        response_parts.append("   • Block public access on all S3 buckets")
        response_parts.append("   • Enable versioning on critical buckets")
        response_parts.append("   • Enable AWS CloudTrail for audit logging")
        
        return {
            'success': True,
            'response': "\n".join(response_parts),
            'type': 'security_audit'
        }
    
    async def _handle_health_check(self, details: Dict) -> Dict:
        """Complete health check"""
        force_refresh = details.get('force_refresh', False)
        
        if force_refresh:
            self._refresh_resource_cache(force=True)
        else:
            self._refresh_resource_cache(force=False)
        
        cost_result = await self._handle_cost_analysis(details)
        security_result = await self._handle_security_audit(details)
        last_updated = self.resource_cache.get('last_updated', 'Unknown')
        
        response_parts = [
            "🏥 **AWS Account Complete Health Check**",
            "=" * 50,
            f"📅 Data as of: {last_updated[:19]}",
            f"{'🔄 Fresh data' if force_refresh else '⚡ Cached data (30s TTL)'}\n",
            "💰 **Cost Health**",
            cost_result.get('response', '').split('\n')[:3],
            "\n🔒 **Security Health**",
            security_result.get('response', '').split('\n')[:5],
            "\n📊 **Overall Assessment**"
        ]
        
        # Flatten the list
        flat_response = []
        for part in response_parts:
            if isinstance(part, list):
                flat_response.extend(part)
            else:
                flat_response.append(part)
        
        return {
            'success': True,
            'response': "\n".join(flat_response),
            'type': 'health_check'
        }
    
    async def _handle_general_query(self, user_input: str, intent: Dict) -> Dict:
        """Handle general AWS queries"""
        force_refresh = intent.get('force_refresh', False)
        
        if force_refresh:
            self._refresh_resource_cache(force=True)
        
        prompt = f"""
        As an AWS Solutions Architect, answer this question:
        
        User: {user_input}
        
        Current AWS Environment Context:
        - Account: {self.account_id}
        - Region: {self.region}
        - EC2 Instances: {len(self.resource_cache.get('ec2', []))} total, {len([i for i in self.resource_cache.get('ec2', []) if i['state'] == 'running'])} running
        - S3 Buckets: {len(self.resource_cache.get('s3', []))} total
        - Data as of: {self.resource_cache.get('last_updated', 'Unknown')[:19]}
        
        Provide a helpful, expert response. Be concise and specific.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a senior AWS Solutions Architect. Provide expert guidance."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=500
        )
        
        return {
            'success': True,
            'response': response.choices[0].message.content,
            'type': 'general'
        }
    
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """Process user request"""
        try:
            # Parse intent
            intent = self._parse_intent(user_input)
            service = intent.get('service')
            action = intent.get('action')
            details = intent.get('details', {})
            details['force_refresh'] = intent.get('force_refresh', False)
            
            logger.info(f"Intent: service={service}, action={action}, force_refresh={details['force_refresh']}")
            
            # Route to appropriate handler
            if service == 'ec2' and action == 'list':
                return await self._handle_ec2_list(details)
            elif service == 's3' and action == 'list':
                return await self._handle_s3_list(details)
            elif service == 'ec2' and action == 'analyze':
                return await self._handle_analyze_ec2(details)
            elif action == 'cost':
                return await self._handle_cost_analysis(details)
            elif action == 'security':
                return await self._handle_security_audit(details)
            elif action == 'health':
                return await self._handle_health_check(details)
            else:
                return await self._handle_general_query(user_input, intent)
            
        except Exception as e:
            logger.error(f"Error processing request: {e}")
            return {
                'success': False,
                'response': f"I encountered an error: {str(e)}",
                'error': str(e)
            }
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        if self.aws_configured:
            instance_count = len(self.resource_cache.get('ec2', []))
            bucket_count = len(self.resource_cache.get('s3', []))
            return [
                f"✅ Connected to AWS Account: {self.account_id}",
                f"📊 {instance_count} EC2 instances | {bucket_count} S3 buckets",
                "💰 Cost Optimization - Find savings with specific actions",
                "🔒 Security Audits - Get step-by-step remediation",
                "📈 Usage Analysis - Understand your usage patterns",
                "🏥 Complete Health Check - Combined cost, security, performance",
                "🔄 Use 'refresh' or 'update' to get the latest data"
            ]
        else:
            return [
                "⚠️ AWS not configured - Add credentials to .env file",
                "📝 Architecture Guidance - Expert advice without actual resources",
                "💡 Best Practices - AWS Well-Architected framework"
            ]