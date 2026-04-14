import base64
import os
import logging
from typing import Dict

logger = logging.getLogger(__name__)


class ImageAnalyzer:
    """Analyze architecture diagrams and extract requirements"""
    
    def __init__(self, openai_client):
        self.client = openai_client
    
    async def analyze_architecture(self, image_path: str) -> Dict:
        """
        Analyze architecture diagram and extract requirements
        
        Returns:
            Dict with analysis results
        """
        if not os.path.exists(image_path):
            return {'success': False, 'error': f'Image file not found: {image_path}'}
        
        # Read and encode image
        with open(image_path, 'rb') as f:
            image_data = f.read()
            base64_image = base64.b64encode(image_data).decode('utf-8')
        
        # Detect image type
        import imghdr
        image_type = imghdr.what(image_path) or 'png'
        
        prompt = """
        Analyze this architecture diagram and provide:
        
        1. **Components**: List all services/resources identified
        2. **Connections**: How components connect (data flow)
        3. **Pattern**: Architecture pattern (microservices, serverless, etc.)
        4. **Requirements**: Extract infrastructure requirements:
           - Compute (EC2, Lambda)
           - Storage (S3, RDS, DynamoDB)
           - Networking (VPC, Load Balancers)
           - Security (IAM, Security Groups)
        5. **Terraform Resources**: Map to Terraform resource types
        6. **Missing Info**: What's not shown that would be needed
        
        Return as structured text.
        """
        
        try:
            response = await self.client.chat.completions.create(
                model="gpt-4-turbo",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/{image_type};base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ],
                max_tokens=2000,
                temperature=0.1
            )
            
            return {
                'success': True,
                'analysis': response.choices[0].message.content,
                'image_type': image_type
            }
        except Exception as e:
            logger.error(f"Error analyzing image: {e}")
            return {'success': False, 'error': str(e)}
    
    async def generate_requirements(self, image_path: str) -> str:
        """Generate formal requirements from architecture diagram"""
        analysis = await self.analyze_architecture(image_path)
        
        if not analysis['success']:
            return f"Error analyzing diagram: {analysis.get('error', 'Unknown error')}"
        
        prompt = f"""
        Based on this architecture analysis, create a detailed requirements document:
        
        {analysis['analysis']}
        
        Format as:
        # Architecture Requirements
        
        ## Overview
        [Brief description]
        
        ## Infrastructure Requirements
        - [List all infrastructure needs]
        
        ## Terraform Resources Needed
        - [List with resource types]
        
        ## Security Requirements
        - [List security needs]
        
        ## Next Steps
        1. [First step]
        2. [Second step]
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a Solutions Architect creating requirements documents."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2,
            max_tokens=1500
        )
        
        return response.choices[0].message.content