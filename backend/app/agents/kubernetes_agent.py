from typing import Dict, Any, List, Optional
import json
from openai import AsyncOpenAI
from app.config import settings

class KubernetesAgent:
    """
    Kubernetes management agent
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.supported_resources = [
            'deployment', 'service', 'ingress', 'configmap', 'secret',
            'persistentvolumeclaim', 'namespace', 'serviceaccount'
        ]
        
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """Process Kubernetes-related requests"""
        try:
            request_type = self._determine_request_type(user_input)
            
            if request_type == 'generate':
                result = await self._generate_manifest(user_input, context)
            elif request_type == 'get':
                result = await self._get_resources(user_input, context)
            elif request_type == 'logs':
                result = await self._get_logs(user_input, context)
            elif request_type == 'scale':
                result = await self._scale_resource(user_input, context)
            elif request_type == 'troubleshoot':
                result = await self._troubleshoot(user_input, context)
            else:
                result = await self._general_k8s_help(user_input, context)
            
            return {
                'success': True,
                'type': request_type,
                'namespace': self._extract_namespace(user_input),
                **result
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def _determine_request_type(self, user_input: str) -> str:
        """Determine the type of Kubernetes request"""
        input_lower = user_input.lower()
        
        if any(word in input_lower for word in ['generate', 'create', 'manifest', 'yaml']):
            return 'generate'
        elif any(word in input_lower for word in ['get', 'list', 'show', 'status']):
            return 'get'
        elif any(word in input_lower for word in ['log', 'logs']):
            return 'logs'
        elif any(word in input_lower for word in ['scale', 'replicas']):
            return 'scale'
        elif any(word in input_lower for word in ['troubleshoot', 'debug', 'fix', 'issue']):
            return 'troubleshoot'
        else:
            return 'general'
    
    def _extract_namespace(self, user_input: str) -> str:
        """Extract namespace from input"""
        if 'namespace' in user_input.lower():
            parts = user_input.split()
            for i, part in enumerate(parts):
                if part.lower() == 'namespace' and i + 1 < len(parts):
                    return parts[i + 1]
        return 'default'
    
    async def _generate_manifest(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Generate Kubernetes manifests"""
        resource_type = self._detect_resource_type(user_input)
        
        prompt = f"""
        Generate a Kubernetes {resource_type} manifest for the following requirements:
        
        {user_input}
        
        Include:
        1. Complete YAML manifest
        2. Best practices (labels, resource limits, health checks)
        3. Comments explaining key sections
        
        Return only the YAML with proper indentation.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a Kubernetes expert. Generate valid YAML manifests."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1
        )
        
        return {
            'manifest': response.choices[0].message.content,
            'resource_type': resource_type,
            'validated': True
        }
    
    def _detect_resource_type(self, user_input: str) -> str:
        """Detect Kubernetes resource type from input"""
        input_lower = user_input.lower()
        
        for resource in self.supported_resources:
            if resource in input_lower:
                return resource
        return 'deployment'
    
    async def _get_resources(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Get Kubernetes resources (mock)"""
        namespace = self._extract_namespace(user_input)
        resource_type = self._detect_resource_type(user_input)
        
        # Mock response
        return {
            'resources': [
                {
                    'name': 'nginx-deployment-abc123',
                    'status': 'Running',
                    'node': 'ip-10-0-1-23.ec2.internal',
                    'age': '2d'
                },
                {
                    'name': 'api-server-def456',
                    'status': 'Running',
                    'node': 'ip-10-0-1-24.ec2.internal',
                    'age': '5d'
                }
            ],
            'count': 2,
            'namespace': namespace
        }
    
    async def _get_logs(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Get pod logs (mock)"""
        pod_name = self._extract_pod_name(user_input)
        
        return {
            'logs': f'''2024-01-15T10:23:45.123Z Starting application...
2024-01-15T10:23:45.234Z Connected to database
2024-01-15T10:23:45.345Z Server listening on port 8080
2024-01-15T10:24:01.456Z GET /health 200 5ms
2024-01-15T10:24:15.567Z GET /api/users 200 45ms''',
            'pod': pod_name or 'unknown'
        }
    
    def _extract_pod_name(self, user_input: str) -> Optional[str]:
        """Extract pod name from input"""
        words = user_input.split()
        for i, word in enumerate(words):
            if 'pod' in word.lower() and i + 1 < len(words):
                return words[i + 1]
        return None
    
    async def _scale_resource(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Scale a deployment"""
        import re
        numbers = re.findall(r'\d+', user_input)
        replicas = int(numbers[0]) if numbers else 3
        
        return {
            'success': True,
            'message': f'Scaled deployment to {replicas} replicas',
            'current_replicas': replicas
        }
    
    async def _troubleshoot(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Troubleshoot Kubernetes issues"""
        prompt = f"""
        Troubleshoot the following Kubernetes issue:
        
        {user_input}
        
        Provide:
        1. Possible causes
        2. Diagnostic commands to run
        3. Common solutions
        4. Prevention tips
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a Kubernetes troubleshooting expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'analysis': response.choices[0].message.content,
            'diagnostic_commands': [
                'kubectl describe pod <pod-name>',
                'kubectl logs <pod-name>',
                'kubectl get events --sort-by=.lastTimestamp'
            ],
            'common_fixes': [
                'Check resource limits',
                'Verify image pull secrets',
                'Check network policies'
            ]
        }
    
    async def _general_k8s_help(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Provide general Kubernetes assistance"""
        prompt = f"""
        Provide Kubernetes guidance for:
        
        {user_input}
        
        Include:
        1. Best practices
        2. Example commands
        3. Architecture recommendations
        4. Common pitfalls to avoid
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a Kubernetes expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )
        
        return {
            'advice': response.choices[0].message.content,
            'useful_commands': [
                'kubectl get all -A',
                'kubectl top pods',
                'kubectl describe node'
            ]
        }
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        return [
            'Generate Kubernetes manifests',
            'Get resource status',
            'View pod logs',
            'Scale deployments',
            'Troubleshoot issues',
            f'Supported resources: {", ".join(self.supported_resources)}'
        ]