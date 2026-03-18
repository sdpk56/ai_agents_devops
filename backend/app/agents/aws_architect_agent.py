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

class Tool:
    """Base class for AWS tools"""
    def __init__(self, name: str, description: str, func: Callable):
        self.name = name
        self.description = description
        self.func = func
    
    async def execute(self, **kwargs):
        return await self.func(**kwargs)

class AutonomousAWSAgent:
    """
    Autonomous AWS Solutions Architect Agent
    Uses ReAct pattern to think, plan, and execute complex AWS tasks
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.aws_session = None
        self.account_id = None
        self.region = settings.AWS_DEFAULT_REGION or 'us-east-1'
        self.conversation_history = []
        self.current_plan = []
        self.environment_context = {}
        
        # Initialize AWS if configured
        self._init_aws()
        
        # Register available tools
        self.tools = self._register_tools()
        
        logger.info("🚀 Autonomous AWS Architect Agent initialized")
    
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
                
                # Build environment context
                self._build_environment_context()
                
                logger.info(f"✅ Connected to AWS Account: {self.account_id}")
        except Exception as e:
            logger.warning(f"AWS not configured: {e}")
            self.aws_session = None
    
    def _build_environment_context(self):
        """Build context about the AWS environment"""
        if not self.aws_session:
            return
        
        try:
            # Get basic environment info
            ec2 = self.aws_session.client('ec2')
            
            # Count instances by state
            instances = ec2.describe_instances(MaxResults=100)
            instance_count = 0
            running_count = 0
            instance_types = {}
            
            for reservation in instances['Reservations']:
                for instance in reservation['Instances']:
                    instance_count += 1
                    if instance['State']['Name'] == 'running':
                        running_count += 1
                    itype = instance['InstanceType']
                    instance_types[itype] = instance_types.get(itype, 0) + 1
            
            # Get VPC count
            vpcs = ec2.describe_vpcs()
            
            self.environment_context = {
                'account_id': self.account_id,
                'region': self.region,
                'ec2_instances': {
                    'total': instance_count,
                    'running': running_count,
                    'types': instance_types
                },
                'vpc_count': len(vpcs['Vpcs']),
                'last_updated': datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Failed to build environment context: {e}")
    
    def _register_tools(self) -> Dict[str, Tool]:
        """Register all available AWS tools"""
        tools = {}
        
        # EC2 Tools
        tools['list_ec2_instances'] = Tool(
            name="list_ec2_instances",
            description="List all EC2 instances with their details",
            func=self._list_ec2_instances
        )
        
        tools['analyze_ec2_usage'] = Tool(
            name="analyze_ec2_usage",
            description="Analyze EC2 usage patterns and recommend optimizations",
            func=self._analyze_ec2_usage
        )
        
        # S3 Tools
        tools['analyze_s3_buckets'] = Tool(
            name="analyze_s3_buckets",
            description="Analyze S3 buckets for security and cost",
            func=self._analyze_s3_buckets
        )
        
        # Cost Tools
        tools['find_cost_savings'] = Tool(
            name="find_cost_savings",
            description="Find cost savings opportunities across all services",
            func=self._find_cost_savings
        )
        
        # Security Tools
        tools['security_audit'] = Tool(
            name="security_audit",
            description="Perform basic security audit",
            func=self._security_audit
        )
        
        return tools
    
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """
        Process user request using autonomous reasoning
        """
        try:
            # Add to conversation history
            self.conversation_history.append({
                'role': 'user',
                'content': user_input,
                'timestamp': datetime.now().isoformat()
            })
            
            # For cost savings requests, use a specialized handler
            if 'cost' in user_input.lower() or 'save' in user_input.lower() or 'saving' in user_input.lower():
                return await self._handle_cost_savings_request(user_input)
            
            # For security requests
            elif 'security' in user_input.lower() or 'secure' in user_input.lower() or 'audit' in user_input.lower():
                return await self._handle_security_request(user_input)
            
            # For general EC2 requests
            elif 'ec2' in user_input.lower() or 'instance' in user_input.lower():
                return await self._handle_ec2_request(user_input)
            
            # For S3 requests
            elif 's3' in user_input.lower() or 'bucket' in user_input.lower():
                return await self._handle_s3_request(user_input)
            
            # For general architecture requests
            elif 'architecture' in user_input.lower() or 'design' in user_input.lower():
                return await self._handle_architecture_request(user_input)
            
            # Default: use LLM to understand and route
            else:
                return await self._handle_general_request(user_input)
            
        except Exception as e:
            logger.error(f"Error processing request: {e}")
            return {
                'success': False,
                'response': f"I encountered an error: {str(e)}. Please try again.",
                'error': str(e)
            }
    
    async def _handle_cost_savings_request(self, user_input: str) -> Dict:
        """Handle cost savings requests with multi-step analysis"""
        try:
            response_parts = []
            
            # Step 1: Analyze EC2 usage
            if self.aws_session:
                ec2_analysis = await self._analyze_ec2_usage()
                if 'error' not in ec2_analysis:
                    response_parts.append("**📊 EC2 Analysis:**")
                    
                    if ec2_analysis['analysis']['underutilized']:
                        response_parts.append(f"\n🔻 **Underutilized Instances** ({len(ec2_analysis['analysis']['underutilized'])} found):")
                        for i in ec2_analysis['analysis']['underutilized'][:3]:
                            response_parts.append(f"   • {i['name']} ({i['type']}) - {i['avg_cpu']}% CPU - {i['suggestion']}")
                    
                    if ec2_analysis.get('potential_savings', 0) > 0:
                        response_parts.append(f"\n💰 **Potential Monthly Savings:** ${ec2_analysis['potential_savings']}")
                    
                    if ec2_analysis.get('recommendations'):
                        response_parts.append("\n📋 **Recommendations:**")
                        for rec in ec2_analysis['recommendations'][:3]:
                            response_parts.append(f"   • {rec}")
            
            # Step 2: Analyze S3 for cost savings
            if self.aws_session:
                s3_analysis = await self._analyze_s3_buckets()
                if 'error' not in s3_analysis and s3_analysis.get('cost_recommendations'):
                    response_parts.append("\n\n**📦 S3 Cost Opportunities:**")
                    for rec in s3_analysis['cost_recommendations'][:3]:
                        response_parts.append(f"   • {rec['bucket']}: {rec['suggestion']}")
            
            # Step 3: General cost recommendations
            response_parts.append("\n\n**💡 General Cost Optimization Tips:**")
            response_parts.append("   • Use Spot Instances for non-production workloads")
            response_parts.append("   • Consider Savings Plans or Reserved Instances for steady-state workloads")
            response_parts.append("   • Implement auto-scaling to match capacity with demand")
            response_parts.append("   • Clean up unused EBS volumes and snapshots")
            response_parts.append("   • Use S3 lifecycle policies to move old data to Glacier")
            
            return {
                'success': True,
                'response': "\n".join(response_parts),
                'type': 'cost_analysis'
            }
            
        except Exception as e:
            return {
                'success': False,
                'response': f"Error analyzing costs: {str(e)}"
            }
    
    async def _handle_security_request(self, user_input: str) -> Dict:
        """Handle security audit requests"""
        try:
            audit = await self._security_audit()
            
            if 'error' in audit:
                return {
                    'success': False,
                    'response': f"Security audit failed: {audit['error']}"
                }
            
            response_parts = ["**🔒 Security Audit Results:**\n"]
            
            if audit['findings']:
                response_parts.append(f"Found {audit['total_findings']} security findings:")
                for finding in audit['findings']:
                    if isinstance(finding, dict):
                        response_parts.append(f"   • {finding.get('bucket', 'Unknown')}: {', '.join(finding.get('issues', []))}")
                    else:
                        response_parts.append(f"   • {finding}")
            else:
                response_parts.append("✅ No critical security issues found.")
            
            response_parts.append("\n**📋 Security Recommendations:**")
            response_parts.append("   • Enable S3 bucket encryption by default")
            response_parts.append("   • Enable versioning on critical buckets")
            response_parts.append("   • Review IAM permissions regularly")
            response_parts.append("   • Enable AWS CloudTrail for audit logging")
            
            return {
                'success': True,
                'response': "\n".join(response_parts),
                'type': 'security_audit'
            }
            
        except Exception as e:
            return {
                'success': False,
                'response': f"Error in security audit: {str(e)}"
            }
    
    async def _handle_ec2_request(self, user_input: str) -> Dict:
        """Handle EC2-specific requests"""
        try:
            if 'list' in user_input.lower() or 'show' in user_input.lower():
                instances = await self._list_ec2_instances()
                
                if 'error' in instances:
                    return {
                        'success': False,
                        'response': f"Error listing instances: {instances['error']}"
                    }
                
                response_parts = [f"**📊 EC2 Instances in {instances.get('region', 'us-east-1')}**"]
                response_parts.append(f"Total: {instances['total_instances']} | Running: {instances['running_instances']} | Stopped: {instances['stopped_instances']}")
                response_parts.append(f"Estimated monthly cost: ${instances.get('estimated_monthly_cost', 0)}\n")
                
                for i in instances['instances']:
                    status_icon = "🟢" if i['state'] == 'running' else "🔴"
                    response_parts.append(f"{status_icon} **{i['name']}** ({i['id']})")
                    response_parts.append(f"   Type: {i['type']} | AZ: {i['az']} | Cost: ${i['monthly_cost_estimate']}/month")
                
                return {
                    'success': True,
                    'response': "\n".join(response_parts),
                    'type': 'ec2_list',
                    'data': instances
                }
            
            elif 'analyze' in user_input.lower() or 'usage' in user_input.lower():
                analysis = await self._analyze_ec2_usage()
                
                if 'error' in analysis:
                    return {
                        'success': False,
                        'response': f"Error analyzing EC2: {analysis['error']}"
                    }
                
                response_parts = ["**📊 EC2 Usage Analysis:**\n"]
                
                if analysis['analysis']['underutilized']:
                    response_parts.append(f"🔻 **Underutilized Instances:** {len(analysis['analysis']['underutilized'])} found")
                    for i in analysis['analysis']['underutilized'][:3]:
                        response_parts.append(f"   • {i['name']}: {i['avg_cpu']}% CPU - {i['suggestion']}")
                
                if analysis['analysis']['overutilized']:
                    response_parts.append(f"\n🔥 **Overutilized Instances:** {len(analysis['analysis']['overutilized'])} found")
                    for i in analysis['analysis']['overutilized'][:3]:
                        response_parts.append(f"   • {i['name']}: {i['avg_cpu']}% CPU - {i['suggestion']}")
                
                if analysis.get('potential_savings', 0) > 0:
                    response_parts.append(f"\n💰 **Potential Monthly Savings:** ${analysis['potential_savings']}")
                
                response_parts.append("\n📋 **Recommendations:**")
                for rec in analysis.get('recommendations', []):
                    response_parts.append(f"   • {rec}")
                
                return {
                    'success': True,
                    'response': "\n".join(response_parts),
                    'type': 'ec2_analysis'
                }
            
            else:
                return {
                    'success': True,
                    'response': "I can help you with EC2 instances. Try:\n• 'list my ec2 instances'\n• 'analyze ec2 usage'\n• 'find cost savings'"
                }
            
        except Exception as e:
            return {
                'success': False,
                'response': f"Error processing EC2 request: {str(e)}"
            }
    
    async def _handle_s3_request(self, user_input: str) -> Dict:
        """Handle S3-specific requests"""
        try:
            analysis = await self._analyze_s3_buckets()
            
            if 'error' in analysis:
                return {
                    'success': False,
                    'response': f"Error analyzing S3: {analysis['error']}"
                }
            
            response_parts = [f"**📦 S3 Buckets Analysis** (Total: {analysis['total_buckets']})\n"]
            
            if analysis.get('security_issues'):
                response_parts.append(f"🔒 **Security Issues:** {len(analysis['security_issues'])} buckets have issues")
                for issue in analysis['security_issues'][:3]:
                    response_parts.append(f"   • {issue['bucket']}: {', '.join(issue['issues'])}")
            
            if analysis.get('cost_recommendations'):
                response_parts.append(f"\n💰 **Cost Optimization Opportunities:**")
                for rec in analysis['cost_recommendations'][:3]:
                    response_parts.append(f"   • {rec['bucket']}: {rec['suggestion']}")
            
            return {
                'success': True,
                'response': "\n".join(response_parts),
                'type': 's3_analysis'
            }
            
        except Exception as e:
            return {
                'success': False,
                'response': f"Error processing S3 request: {str(e)}"
            }
    
    async def _handle_architecture_request(self, user_input: str) -> Dict:
        """Handle architecture design requests"""
        prompt = f"""
        As an AWS Solutions Architect, provide a concise architecture recommendation for:

        {user_input}

        Provide:
        1. Recommended architecture pattern
        2. Key AWS services to use
        3. Critical considerations
        4. Estimated cost range

        Be specific and practical.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a senior AWS Solutions Architect. Provide concise, expert advice."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=500
        )
        
        return {
            'success': True,
            'response': response.choices[0].message.content,
            'type': 'architecture'
        }
    
    async def _handle_general_request(self, user_input: str) -> Dict:
        """Handle general AWS questions"""
        context = ""
        if self.environment_context:
            context = f"\nCurrent environment: {json.dumps(self.environment_context, indent=2)}"
        
        prompt = f"""
        As an AWS Solutions Architect, answer:

        {user_input}
        {context}

        Provide a helpful, expert response. Be concise but thorough.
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
    
    # Tool Implementations
    
    async def _list_ec2_instances(self, region: Optional[str] = None) -> Dict:
        """List EC2 instances with rich details"""
        if not self.aws_session:
            return {"error": "AWS not configured", "instances": []}
        
        try:
            ec2 = self.aws_session.client('ec2', region_name=region or self.region)
            response = ec2.describe_instances()
            
            instances = []
            total_cost_estimate = 0
            
            for reservation in response['Reservations']:
                for instance in reservation['Instances']:
                    # Get instance name
                    name = 'Unnamed'
                    if 'Tags' in instance:
                        for tag in instance['Tags']:
                            if tag['Key'] == 'Name':
                                name = tag['Value']
                                break
                    
                    # Calculate estimated monthly cost
                    hourly_rate = self._get_instance_hourly_rate(instance['InstanceType'])
                    if instance['State']['Name'] == 'running':
                        monthly_cost = hourly_rate * 24 * 30
                        total_cost_estimate += monthly_cost
                    else:
                        monthly_cost = 0
                    
                    instances.append({
                        'id': instance['InstanceId'],
                        'name': name,
                        'type': instance['InstanceType'],
                        'state': instance['State']['Name'],
                        'az': instance['Placement']['AvailabilityZone'],
                        'launch_time': instance['LaunchTime'].isoformat(),
                        'public_ip': instance.get('PublicIpAddress'),
                        'private_ip': instance.get('PrivateIpAddress'),
                        'monthly_cost_estimate': round(monthly_cost, 2)
                    })
            
            return {
                'instances': instances,
                'total_instances': len(instances),
                'running_instances': sum(1 for i in instances if i['state'] == 'running'),
                'stopped_instances': sum(1 for i in instances if i['state'] == 'stopped'),
                'estimated_monthly_cost': round(total_cost_estimate, 2),
                'region': region or self.region
            }
            
        except Exception as e:
            logger.error(f"Error listing EC2 instances: {e}")
            return {"error": str(e), "instances": []}
    
    async def _analyze_ec2_usage(self) -> Dict:
        """Analyze EC2 usage and provide recommendations"""
        if not self.aws_session:
            return {"error": "AWS not configured"}
        
        try:
            # Get instances
            instances_result = await self._list_ec2_instances()
            instances = instances_result.get('instances', [])
            
            # Get CloudWatch metrics for CPU usage
            cloudwatch = self.aws_session.client('cloudwatch')
            
            underutilized = []
            overutilized = []
            right_sized = []
            
            for instance in instances:
                if instance['state'] != 'running':
                    continue
                
                # Get average CPU for last 7 days
                end_time = datetime.utcnow()
                start_time = end_time - timedelta(days=7)
                
                try:
                    metrics = cloudwatch.get_metric_statistics(
                        Namespace='AWS/EC2',
                        MetricName='CPUUtilization',
                        Dimensions=[{'Name': 'InstanceId', 'Value': instance['id']}],
                        StartTime=start_time,
                        EndTime=end_time,
                        Period=3600,
                        Statistics=['Average']
                    )
                    
                    if metrics['Datapoints']:
                        avg_cpu = sum(p['Average'] for p in metrics['Datapoints']) / len(metrics['Datapoints'])
                        
                        # Analyze usage
                        if avg_cpu < 10:
                            underutilized.append({
                                'id': instance['id'],
                                'name': instance['name'],
                                'type': instance['type'],
                                'avg_cpu': round(avg_cpu, 2),
                                'suggestion': f"Consider downsizing or using t3 burstable instances"
                            })
                        elif avg_cpu > 80:
                            overutilized.append({
                                'id': instance['id'],
                                'name': instance['name'],
                                'type': instance['type'],
                                'avg_cpu': round(avg_cpu, 2),
                                'suggestion': f"Consider upgrading instance type"
                            })
                        else:
                            right_sized.append({
                                'id': instance['id'],
                                'name': instance['name'],
                                'type': instance['type'],
                                'avg_cpu': round(avg_cpu, 2)
                            })
                except:
                    continue
            
            # Calculate potential savings
            potential_savings = 0
            for i in underutilized:
                current_rate = self._get_instance_hourly_rate(i['type'])
                suggested_rate = self._get_instance_hourly_rate('t3.small')
                if current_rate > suggested_rate:
                    potential_savings += (current_rate - suggested_rate) * 24 * 30
            
            recommendations = []
            if underutilized:
                recommendations.append(f"Downsize {len(underutilized)} underutilized instances to save ~${round(potential_savings, 2)}/month")
            if overutilized:
                recommendations.append(f"Upgrade {len(overutilized)} overutilized instances for better performance")
            recommendations.append("Consider using Spot Instances for non-production workloads")
            recommendations.append("Implement auto-scaling based on CPU metrics")
            
            return {
                'analysis': {
                    'underutilized': underutilized,
                    'overutilized': overutilized,
                    'right_sized': right_sized
                },
                'recommendations': recommendations,
                'potential_savings': round(potential_savings, 2)
            }
            
        except Exception as e:
            logger.error(f"Error analyzing EC2 usage: {e}")
            return {"error": str(e)}
    
    async def _analyze_s3_buckets(self) -> Dict:
        """Analyze S3 buckets for security and cost"""
        if not self.aws_session:
            return {"error": "AWS not configured"}
        
        try:
            s3 = self.aws_session.client('s3')
            response = s3.list_buckets()
            
            security_issues = []
            cost_recommendations = []
            
            for bucket in response['Buckets']:
                bucket_name = bucket['Name']
                issues = []
                
                # Check bucket policy
                try:
                    policy = s3.get_bucket_policy(Bucket=bucket_name)
                    if 'Principal":"*"' in policy['Policy']:
                        issues.append("Bucket policy allows public access")
                except:
                    pass
                
                # Check encryption
                try:
                    encryption = s3.get_bucket_encryption(Bucket=bucket_name)
                except:
                    issues.append("No default encryption enabled")
                
                # Check versioning
                try:
                    versioning = s3.get_bucket_versioning(Bucket=bucket_name)
                    if not versioning.get('Status') == 'Enabled':
                        issues.append("Versioning not enabled")
                except:
                    pass
                
                if issues:
                    security_issues.append({
                        'bucket': bucket_name,
                        'issues': issues
                    })
                
                # Cost recommendations
                cost_recommendations.append({
                    'bucket': bucket_name,
                    'suggestion': "Consider lifecycle policies to move old data to Glacier"
                })
            
            return {
                'security_issues': security_issues,
                'cost_recommendations': cost_recommendations[:3],  # Limit to 3 recommendations
                'total_buckets': len(response['Buckets']),
                'buckets_with_issues': len(security_issues)
            }
            
        except Exception as e:
            logger.error(f"Error analyzing S3 buckets: {e}")
            return {"error": str(e)}
    
    async def _find_cost_savings(self) -> Dict:
        """Find cost savings opportunities"""
        if not self.aws_session:
            return {"error": "AWS not configured"}
        
        try:
            # Combine analyses
            ec2_analysis = await self._analyze_ec2_usage()
            s3_analysis = await self._analyze_s3_buckets()
            
            total_potential = ec2_analysis.get('potential_savings', 0)
            
            recommendations = []
            if 'error' not in ec2_analysis:
                recommendations.extend(ec2_analysis.get('recommendations', []))
            
            if 'error' not in s3_analysis and s3_analysis.get('cost_recommendations'):
                recommendations.append("Implement S3 lifecycle policies for cost optimization")
            
            return {
                'total_potential_savings': total_potential,
                'recommendations': recommendations[:5],
                'analysis_complete': True
            }
            
        except Exception as e:
            return {"error": str(e)}
    
    async def _security_audit(self) -> Dict:
        """Perform basic security audit"""
        findings = []
        
        # Check S3 buckets
        s3_analysis = await self._analyze_s3_buckets()
        if 'error' not in s3_analysis and s3_analysis.get('security_issues'):
            findings.extend(s3_analysis['security_issues'])
        
        return {
            'findings': findings,
            'total_findings': len(findings)
        }
    
    def _get_instance_hourly_rate(self, instance_type: str) -> float:
        """Get estimated hourly rate for instance type"""
        rates = {
            't2.nano': 0.0058, 't2.micro': 0.0116, 't2.small': 0.023,
            't2.medium': 0.0464, 't2.large': 0.0928, 't2.xlarge': 0.1856,
            't3.nano': 0.0052, 't3.micro': 0.0104, 't3.small': 0.0208,
            't3.medium': 0.0416, 't3.large': 0.0832, 't3.xlarge': 0.1664,
            'm5.large': 0.096, 'm5.xlarge': 0.192, 'm5.2xlarge': 0.384,
            'c5.large': 0.085, 'c5.xlarge': 0.17, 'c5.2xlarge': 0.34,
            'r5.large': 0.126, 'r5.xlarge': 0.252, 'r5.2xlarge': 0.504
        }
        return rates.get(instance_type, 0.10)
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        return [
            '💰 **Cost Optimization** - Find savings automatically',
            '🔒 **Security Audits** - Proactive security checks',
            '📊 **Resource Analysis** - Deep dive into your AWS resources',
            '🏗️ **Architecture Design** - Suggest optimal architectures',
            '📈 **Usage Analytics** - Understand your usage patterns',
            '🎯 **Intelligent Recommendations** - Context-aware suggestions'
        ]