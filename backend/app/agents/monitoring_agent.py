from typing import Dict, Any, List, Optional
import json
from openai import AsyncOpenAI
from app.config import settings

class MonitoringAgent:
    """
    Monitoring and observability agent
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """Process monitoring-related requests"""
        try:
            request_type = self._determine_request_type(user_input)
            
            if request_type == 'metrics':
                result = await self._get_metrics(user_input, context)
            elif request_type == 'alerts':
                result = await self._check_alerts(user_input, context)
            elif request_type == 'dashboard':
                result = await self._create_dashboard(user_input, context)
            elif request_type == 'logs':
                result = await self._analyze_logs(user_input, context)
            elif request_type == 'health':
                result = await self._check_health(user_input, context)
            else:
                result = await self._general_monitoring_help(user_input, context)
            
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
        """Determine monitoring request type"""
        input_lower = user_input.lower()
        
        if any(word in input_lower for word in ['metric', 'cpu', 'memory', 'performance']):
            return 'metrics'
        elif any(word in input_lower for word in ['alert', 'alarm', 'notification']):
            return 'alerts'
        elif any(word in input_lower for word in ['dashboard', 'grafana', 'chart']):
            return 'dashboard'
        elif any(word in input_lower for word in ['log', 'logging']):
            return 'logs'
        elif any(word in input_lower for word in ['health', 'status', 'uptime']):
            return 'health'
        else:
            return 'general'
    
    async def _get_metrics(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Get system metrics (mock)"""
        # Mock metrics data
        metrics = {
            'cpu': {
                'current': 45,
                'average': 42,
                'max': 78,
                'min': 23,
                'units': '%'
            },
            'memory': {
                'current': 62,
                'average': 58,
                'max': 85,
                'min': 45,
                'units': '%'
            },
            'disk': {
                'current': 78,
                'average': 75,
                'max': 82,
                'min': 70,
                'units': '%'
            },
            'network': {
                'inbound': 125,
                'outbound': 85,
                'units': 'Mbps'
            },
            'requests': {
                'rate': 250,
                'error_rate': 0.5,
                'latency_p95': 245,
                'units': 'ms'
            }
        }
        
        prompt = f"""
        Based on these metrics:
        {json.dumps(metrics, indent=2)}
        
        And the user query: {user_input}
        
        Provide:
        1. Analysis of current metrics
        2. Any anomalies detected
        3. Recommendations for optimization
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a monitoring and observability expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'metrics': metrics,
            'analysis': response.choices[0].message.content,
            'timestamp': '2024-01-15T10:30:00Z'
        }
    
    async def _check_alerts(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Check active alerts (mock)"""
        alerts = [
            {
                'severity': 'WARNING',
                'name': 'High CPU on api-server-1',
                'value': 85,
                'threshold': 80,
                'time': '2024-01-15T10:25:00Z',
                'status': 'firing'
            },
            {
                'severity': 'CRITICAL',
                'name': 'Database connection pool full',
                'value': 95,
                'threshold': 90,
                'time': '2024-01-15T10:28:00Z',
                'status': 'firing'
            },
            {
                'severity': 'INFO',
                'name': 'Deployment completed',
                'value': 'success',
                'time': '2024-01-15T10:20:00Z',
                'status': 'resolved'
            }
        ]
        
        prompt = f"""
        Analyze these alerts:
        {json.dumps(alerts, indent=2)}
        
        User query: {user_input}
        
        Provide:
        1. Alert summary
        2. Prioritization of critical issues
        3. Recommended actions
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an alert management expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'alerts': alerts,
            'analysis': response.choices[0].message.content,
            'total_active': 2,
            'critical_count': 1
        }
    
    async def _create_dashboard(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Create dashboard configuration"""
        prompt = f"""
        Design a monitoring dashboard for:
        
        {user_input}
        
        Include:
        1. Recommended panels/charts
        2. Metrics to track
        3. Layout suggestions
        4. Alert thresholds
        5. Example Grafana/CloudWatch configuration
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a dashboard design expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )
        
        return {
            'design': response.choices[0].message.content,
            'panels': [
                {'title': 'CPU Usage', 'type': 'timeseries', 'metrics': ['cpu']},
                {'title': 'Memory Usage', 'type': 'timeseries', 'metrics': ['memory']},
                {'title': 'Request Rate', 'type': 'timeseries', 'metrics': ['requests']},
                {'title': 'Error Rate', 'type': 'stat', 'metrics': ['errors']}
            ]
        }
    
    async def _analyze_logs(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Analyze logs"""
        # Mock logs
        logs = [
            '2024-01-15 10:23:45 [INFO] Starting application...',
            '2024-01-15 10:23:46 [INFO] Connected to database',
            '2024-01-15 10:23:47 [INFO] Server listening on port 8080',
            '2024-01-15 10:24:01 [INFO] GET /health 200 5ms',
            '2024-01-15 10:24:15 [INFO] GET /api/users 200 45ms',
            '2024-01-15 10:24:30 [ERROR] Failed to connect to cache: connection refused',
            '2024-01-15 10:24:31 [WARN] Retry 1/3 connecting to cache',
            '2024-01-15 10:24:32 [INFO] Successfully connected to cache'
        ]
        
        prompt = f"""
        Analyze these logs:
        {chr(10).join(logs)}
        
        User query: {user_input}
        
        Provide:
        1. Log summary
        2. Error patterns
        3. Performance insights
        4. Recommendations
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a log analysis expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'analysis': response.choices[0].message.content,
            'error_count': 1,
            'warning_count': 1,
            'info_count': 6
        }
    
    async def _check_health(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Check system health"""
        health_status = {
            'overall': 'degraded',
            'services': [
                {'name': 'api-gateway', 'status': 'healthy', 'latency': 45},
                {'name': 'user-service', 'status': 'healthy', 'latency': 120},
                {'name': 'payment-service', 'status': 'degraded', 'latency': 450},
                {'name': 'database', 'status': 'healthy', 'latency': 5},
                {'name': 'cache', 'status': 'healthy', 'latency': 2}
            ],
            'last_updated': '2024-01-15T10:30:00Z'
        }
        
        return {
            'health': health_status,
            'issues': ['payment-service high latency'],
            'recommendations': ['Scale payment-service', 'Check database connections']
        }
    
    async def _general_monitoring_help(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Provide general monitoring assistance"""
        prompt = f"""
        Provide monitoring and observability guidance for:
        
        {user_input}
        
        Include:
        1. Key metrics to monitor
        2. Recommended tools
        3. Alerting strategies
        4. Best practices
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an observability expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )
        
        return {
            'advice': response.choices[0].message.content,
            'tools': ['Prometheus', 'Grafana', 'CloudWatch', 'Datadog'],
            'key_metrics': ['CPU', 'Memory', 'Request Rate', 'Error Rate', 'Latency']
        }
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        return [
            'Real-time metrics collection',
            'Alert management',
            'Dashboard creation',
            'Log analysis',
            'Health checking',
            'Performance monitoring'
        ]