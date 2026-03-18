from typing import Dict, Any, List, Optional
import json
from openai import AsyncOpenAI
from app.config import settings

class SecurityAgent:
    """
    Security and compliance agent
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """Process security-related requests"""
        try:
            request_type = self._determine_request_type(user_input)
            
            if request_type == 'scan':
                result = await self._run_security_scan(user_input, context)
            elif request_type == 'compliance':
                result = await self._check_compliance(user_input, context)
            elif request_type == 'iam':
                result = await self._analyze_iam(user_input, context)
            elif request_type == 'vulnerability':
                result = await self._check_vulnerabilities(user_input, context)
            elif request_type == 'best_practices':
                result = await self._suggest_best_practices(user_input, context)
            else:
                result = await self._general_security_help(user_input, context)
            
            return {
                'success': True,
                'type': request_type,
                **result
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def _determine_request_type(self, user_input: str) -> str:
        """Determine security request type"""
        input_lower = user_input.lower()
        
        if any(word in input_lower for word in ['scan', 'audit', 'inspect']):
            return 'scan'
        elif any(word in input_lower for word in ['compliance', 'soc2', 'hipaa', 'gdpr', 'pci']):
            return 'compliance'
        elif any(word in input_lower for word in ['iam', 'permission', 'role', 'policy']):
            return 'iam'
        elif any(word in input_lower for word in ['vulnerability', 'cve', 'exploit']):
            return 'vulnerability'
        elif any(word in input_lower for word in ['best practice', 'secure', 'hardening']):
            return 'best_practices'
        else:
            return 'general'
    
    async def _run_security_scan(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Run security scan (mock)"""
        findings = [
            {
                'severity': 'HIGH',
                'title': 'Public S3 Bucket',
                'resource': 's3://data-bucket',
                'description': 'S3 bucket is publicly accessible',
                'remediation': 'Block public access and review bucket policies',
                'cve': None
            },
            {
                'severity': 'MEDIUM',
                'title': 'Outdated SSL/TLS',
                'resource': 'api.example.com',
                'description': 'Using TLS 1.0 which is deprecated',
                'remediation': 'Update to TLS 1.2 or higher',
                'cve': 'CVE-2023-1234'
            },
            {
                'severity': 'LOW',
                'title': 'Missing Security Headers',
                'resource': 'web-app',
                'description': 'CSP and HSTS headers not configured',
                'remediation': 'Add security headers to web server config',
                'cve': None
            }
        ]
        
        prompt = f"""
        Analyze these security findings:
        {json.dumps(findings, indent=2)}
        
        User query: {user_input}
        
        Provide:
        1. Executive summary
        2. Critical issues to address immediately
        3. Detailed remediation steps
        4. Risk assessment
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a security expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'findings': findings,
            'analysis': response.choices[0].message.content,
            'summary': {
                'critical': 0,
                'high': 1,
                'medium': 1,
                'low': 1,
                'total': 3
            },
            'risk_score': 65
        }
    
    async def _check_compliance(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Check compliance status"""
        compliance_status = {
            'SOC2': {
                'status': 'Partially Compliant',
                'issues': ['Missing audit logs', 'Incomplete access reviews'],
                'last_audit': '2024-01-01'
            },
            'HIPAA': {
                'status': 'Non-Compliant',
                'issues': ['Encryption at rest not enabled', 'No BAA with AWS'],
                'last_audit': '2024-01-01'
            },
            'GDPR': {
                'status': 'Compliant',
                'issues': [],
                'last_audit': '2024-01-15'
            },
            'PCI-DSS': {
                'status': 'Not Applicable',
                'issues': [],
                'last_audit': None
            }
        }
        
        prompt = f"""
        Analyze compliance status:
        {json.dumps(compliance_status, indent=2)}
        
        User query: {user_input}
        
        Provide:
        1. Compliance gaps summary
        2. Prioritized remediation plan
        3. Timeline estimates
        4. Required documentation
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a compliance expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'compliance': compliance_status,
            'analysis': response.choices[0].message.content,
            'gaps': [
                'Missing encryption at rest for sensitive data',
                'Incomplete audit logging',
                'No BAA with AWS for HIPAA'
            ]
        }
    
    async def _analyze_iam(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Analyze IAM configuration"""
        prompt = f"""
        Provide IAM analysis and recommendations for:
        
        {user_input}
        
        Include:
        1. Least privilege assessment
        2. Overly permissive policies
        3. Unused roles/permissions
        4. Recommended policy structure
        5. Example policies
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an IAM security expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        # Example policy
        example_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": [
                        "s3:GetObject",
                        "s3:ListBucket"
                    ],
                    "Resource": [
                        "arn:aws:s3:::example-bucket",
                        "arn:aws:s3:::example-bucket/*"
                    ],
                    "Condition": {
                        "IpAddress": {
                            "aws:SourceIp": "192.168.1.0/24"
                        }
                    }
                }
            ]
        }
        
        return {
            'analysis': response.choices[0].message.content,
            'findings': [
                'Admin role has full access to all resources',
                '3 unused IAM users detected',
                'Root account has access keys'
            ],
            'recommendations': [
                'Implement least privilege policies',
                'Rotate access keys every 90 days',
                'Enable MFA for all users'
            ],
            'example_policy': example_policy
        }
    
    async def _check_vulnerabilities(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Check for vulnerabilities"""
        vulnerabilities = [
            {
                'cve': 'CVE-2023-12345',
                'package': 'openssl',
                'version': '1.1.1k',
                'severity': 'CRITICAL',
                'description': 'Buffer overflow vulnerability',
                'fixed_in': '1.1.1l'
            },
            {
                'cve': 'CVE-2023-67890',
                'package': 'log4j',
                'version': '2.14.1',
                'severity': 'HIGH',
                'description': 'Remote code execution',
                'fixed_in': '2.17.0'
            }
        ]
        
        prompt = f"""
        Analyze these vulnerabilities:
        {json.dumps(vulnerabilities, indent=2)}
        
        User query: {user_input}
        
        Provide:
        1. Impact assessment
        2. Prioritized remediation
        3. Mitigation steps
        4. Related vulnerabilities
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a vulnerability management expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'vulnerabilities': vulnerabilities,
            'analysis': response.choices[0].message.content,
            'summary': {
                'critical': 1,
                'high': 1,
                'medium': 0,
                'low': 0
            }
        }
    
    async def _suggest_best_practices(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Suggest security best practices"""
        prompt = f"""
        Provide security best practices for:
        
        {user_input}
        
        Include:
        1. Industry standards (CIS, NIST)
        2. Configuration guidelines
        3. Monitoring recommendations
        4. Incident response procedures
        5. Compliance requirements
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a security best practices expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )
        
        return {
            'best_practices': response.choices[0].message.content,
            'standards': ['CIS Benchmarks', 'NIST 800-53', 'ISO 27001'],
            'quick_wins': [
                'Enable MFA for all users',
                'Encrypt data at rest',
                'Enable CloudTrail/audit logs',
                'Use strong password policies'
            ]
        }
    
    async def _general_security_help(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Provide general security assistance"""
        prompt = f"""
        Provide security guidance for:
        
        {user_input}
        
        Include:
        1. Threat modeling
        2. Security controls
        3. Best practices
        4. Tools and services
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a security architect."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )
        
        return {
            'advice': response.choices[0].message.content,
            'tools': ['AWS Security Hub', 'GuardDuty', 'WAF', 'Shield'],
            'frameworks': ['Zero Trust', 'Defense in Depth', 'Principle of Least Privilege']
        }
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        return [
            'Security scanning',
            'Compliance checking (SOC2, HIPAA, GDPR)',
            'IAM analysis',
            'Vulnerability assessment',
            'Security best practices',
            'Threat modeling'
        ]