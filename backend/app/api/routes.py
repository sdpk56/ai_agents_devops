from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from typing import Dict, Any, Optional
import json
import asyncio
from app.agents.aws_architect_agent import AutonomousAWSAgent
from app.agents.aws_architect_agent_enhanced import EnhancedAWSAgent
from app.agents.github_devops_agent import GitHubDevOpsAgent
from app.agents.enhanced_code_agent.agent import EnhancedCodeAgent
from app.agents.infra_agent_enhanced import EnhancedInfrastructureAgent
from app.agents.infra_copilot_agent import InfrastructureCopilot


from app.agents import (
    OrchestratorAgent, InfrastructureAgent,
    KubernetesAgent, MonitoringAgent,
    SecurityAgent, IncidentAgent
)

router = APIRouter()

# Initialize agents
agents = {
    'code': EnhancedCodeAgent(),
    'infra': InfrastructureCopilot(),
    'github': GitHubDevOpsAgent(
        code_agent=EnhancedCodeAgent(),  # Pass reference to code agent
        infra_agent=InfrastructureCopilot()  # Pass reference to infra agent
    ),
    'kubernetes': KubernetesAgent(),
    'aws': EnhancedAWSAgent(),
    'monitoring': MonitoringAgent(),
    'security': SecurityAgent(),
    'incident': IncidentAgent()
}

# Initialize orchestrator with all agents
orchestrator = OrchestratorAgent(agents)

@router.post("/chat")
async def chat(request: Dict[str, Any]):
    """
    Process chat messages through the appropriate agent
    """
    try:
        message = request.get('message', '')
        agent_id = request.get('agent', 'orchestrator')
        context = request.get('context', {})
        
        if not message:
            raise HTTPException(status_code=400, detail="Message is required")
        
        if agent_id == 'orchestrator':
            result = await orchestrator.process_request(message, context)
        else:
            agent = agents.get(agent_id)
            if not agent:
                raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")
            result = await agent.process(message, context)
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/agents")
async def list_agents():
    """
    List all available agents
    """
    agent_list = [
        {
            'id': 'orchestrator',
            'name': 'Orchestrator',
            'description': 'Main coordinator that delegates to specialized agents',
            'capabilities': ['Task delegation', 'Multi-agent coordination', 'Context management']
        },
        {
            'id': 'code',
            'name': 'Code Agent',
            'description': 'Code generation, review, and optimization',
            'capabilities': agents['code'].get_capabilities()
        },
        {
            'id': 'infra',
            'name': 'Infrastructure Agent',
            'description': 'Infrastructure as Code (Terraform, CloudFormation)',
            'capabilities': agents['infra'].get_capabilities()
        },
        {
            'id': 'kubernetes',
            'name': 'Kubernetes Agent',
            'description': 'Kubernetes management and troubleshooting',
            'capabilities': agents['kubernetes'].get_capabilities()
        },
        {
            'id': 'aws',
            'name': 'AWS Agent',
            'description': 'AWS operations and optimization',
            'capabilities': agents['aws'].get_capabilities()
        },
        {
            'id': 'monitoring',
            'name': 'Monitoring Agent',
            'description': 'Monitoring, observability, and alerting',
            'capabilities': agents['monitoring'].get_capabilities()
        },
        {
            'id': 'security',
            'name': 'Security Agent',
            'description': 'Security scanning and compliance',
            'capabilities': agents['security'].get_capabilities()
        },
        {
            'id': 'incident',
            'name': 'Incident Agent',
            'description': 'Incident response and root cause analysis',
            'capabilities': agents['incident'].get_capabilities()
        }
    ]
    
    return {'agents': agent_list}

@router.get("/agents/{agent_id}")
async def get_agent(agent_id: str):
    """
    Get details about a specific agent
    """
    if agent_id == 'orchestrator':
        return {
            'id': 'orchestrator',
            'name': 'Orchestrator',
            'description': 'Main coordinator that delegates to specialized agents',
            'capabilities': ['Task delegation', 'Multi-agent coordination', 'Context management']
        }
    
    agent = agents.get(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")
    
    return {
        'id': agent_id,
        'name': agent.__class__.__name__.replace('Agent', ''),
        'capabilities': agent.get_capabilities()
    }

@router.websocket("/ws/{agent_id}")
async def websocket_endpoint(websocket: WebSocket, agent_id: str):
    """
    WebSocket endpoint for real-time agent interactions
    """
    await websocket.accept()
    
    agent = agents.get(agent_id) if agent_id != 'orchestrator' else orchestrator
    
    if not agent:
        await websocket.close(code=1008, reason=f"Agent '{agent_id}' not found")
        return
    
    try:
        while True:
            # Receive message
            data = await websocket.receive_text()
            request = json.loads(data)
            
            message = request.get('message', '')
            context = request.get('context', {})
            
            # Process request
            result = await agent.process_request(message, context) if agent_id == 'orchestrator' else await agent.process(message, context)
            
            # Send response
            await websocket.send_text(json.dumps(result))
            
    except WebSocketDisconnect:
        print(f"WebSocket disconnected for agent {agent_id}")
    except Exception as e:
        print(f"WebSocket error: {str(e)}")
        await websocket.close(code=1011, reason=str(e))