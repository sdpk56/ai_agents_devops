from typing import Dict, List, Optional
import yaml
from kubernetes import client, config
from kubernetes.client.rest import ApiException

class KubernetesManager:
    """
    Utility class for Kubernetes operations
    """
    
    def __init__(self):
        try:
            config.load_incluster_config()
            self.in_cluster = True
        except:
            try:
                config.load_kube_config()
                self.in_cluster = False
            except:
                print("Warning: Could not load Kubernetes config")
                self.initialized = False
                return
        
        self.core_v1 = client.CoreV1Api()
        self.apps_v1 = client.AppsV1Api()
        self.initialized = True
    
    def get_pods(self, namespace: str = 'default', label_selector: str = None) -> Dict:
        """Get pods in namespace"""
        if not self.initialized:
            return self._mock_pods(namespace)
        
        try:
            pods = self.core_v1.list_namespaced_pod(
                namespace=namespace,
                label_selector=label_selector
            )
            
            result = []
            for pod in pods.items:
                container_statuses = []
                if pod.status.container_statuses:
                    for container in pod.status.container_statuses:
                        container_statuses.append({
                            'name': container.name,
                            'ready': container.ready,
                            'restart_count': container.restart_count,
                            'state': self._get_container_state(container.state)
                        })
                
                result.append({
                    'name': pod.metadata.name,
                    'namespace': pod.metadata.namespace,
                    'status': pod.status.phase,
                    'node': pod.spec.node_name,
                    'age': pod.metadata.creation_timestamp.isoformat(),
                    'containers': container_statuses
                })
            
            return {
                'success': True,
                'pods': result,
                'count': len(result)
            }
            
        except ApiException as e:
            return {
                'success': False,
                'error': f"Kubernetes API error: {e.reason}"
            }
    
    def _get_container_state(self, state) -> str:
        """Get container state as string"""
        if state.running:
            return 'running'
        elif state.waiting:
            return f'waiting: {state.waiting.reason}'
        elif state.terminated:
            return f'terminated: {state.terminated.reason}'
        return 'unknown'
    
    def _mock_pods(self, namespace: str) -> Dict:
        """Mock pod data for testing"""
        return {
            'success': True,
            'pods': [
                {
                    'name': 'nginx-deployment-abc123',
                    'namespace': namespace,
                    'status': 'Running',
                    'node': 'ip-10-0-1-23',
                    'age': '2024-01-13T10:23:45Z',
                    'containers': [
                        {'name': 'nginx', 'ready': True, 'restart_count': 0, 'state': 'running'}
                    ]
                }
            ],
            'count': 1,
            'mock': True
        }
    
    def get_deployments(self, namespace: str = 'default') -> Dict:
        """Get deployments in namespace"""
        if not self.initialized:
            return self._mock_deployments(namespace)
        
        try:
            deployments = self.apps_v1.list_namespaced_deployment(namespace=namespace)
            
            result = []
            for dep in deployments.items:
                result.append({
                    'name': dep.metadata.name,
                    'namespace': dep.metadata.namespace,
                    'replicas': dep.spec.replicas,
                    'available': dep.status.available_replicas or 0,
                    'updated': dep.status.updated_replicas or 0
                })
            
            return {
                'success': True,
                'deployments': result,
                'count': len(result)
            }
            
        except ApiException as e:
            return {
                'success': False,
                'error': f"Kubernetes API error: {e.reason}"
            }
    
    def _mock_deployments(self, namespace: str) -> Dict:
        """Mock deployment data for testing"""
        return {
            'success': True,
            'deployments': [
                {
                    'name': 'nginx-deployment',
                    'namespace': namespace,
                    'replicas': 3,
                    'available': 3,
                    'updated': 3
                }
            ],
            'count': 1,
            'mock': True
        }