"""
Ollama client for Discord bot AI responses.
"""

import ollama
import asyncio
import logging
from typing import Optional, List
from ollama import AsyncClient
from . import config

logger = logging.getLogger("mattybdiscordbot.ollama")

class OllamaClient:
    def __init__(self):
        self.client = ollama.AsyncClient(host=config.OLLAMA_HOST)
        self.model = config.OLLAMA_MODEL
        self.enabled = config.OLLAMA_ENABLED
        self.system_prompt = config.OLLAMA_SYSTEM_PROMPT

    async def check_connection(self) -> bool:
        """Check if Ollama is running and accessible."""
        if not self.enabled:
            return False
            
        try:
            await self.client.list()
            logger.info(f"Connected to Ollama at {config.OLLAMA_HOST}")
            return True
        except Exception as e:
            logger.warning(f"Failed to connect to Ollama: {e}")
            return False
    
    async def check_model(self) -> bool:
        """Check if the specified model is available."""
        if not self.enabled:
            return False
            
        try:
            models_response = await self.client.list()
            
            # Extract models from the response object
            if hasattr(models_response, 'models'):
                models_list = models_response.models
            elif isinstance(models_response, dict) and 'models' in models_response:
                models_list = models_response['models']
            else:
                models_list = models_response
            
            # Extract model names safely
            available_models = []
            for model in models_list:
                if hasattr(model, 'model'):
                    # Ollama Model object
                    model_name = model.model
                elif isinstance(model, dict):
                    # Try different possible keys for model name
                    model_name = model.get('name') or model.get('model') or str(model)
                else:
                    model_name = str(model)
                available_models.append(model_name)
            
            logger.info(f"Available models: {available_models}")
            
            if self.model in available_models:
                logger.info(f"Model {self.model} is available")
                return True
            else:
                logger.warning(f"Model {self.model} not found in available models: {available_models}")
                logger.info(f"Attempting to pull model {self.model}...")
                
                # Try to pull the model
                await self.client.pull(self.model)
                logger.info(f"Successfully pulled model {self.model}")
                return True
                
        except Exception as e:
            logger.error(f"Failed to check/pull model {self.model}: {e}")
            logger.debug(f"Exception details: {type(e).__name__}: {e}")
            return False
    
    async def embed(self, text: str, model: Optional[str] = None) -> Optional[List[float]]:
        """Get an embedding vector for text using Ollama."""
        if not self.enabled:
            return None
        try:
            em_model = model or config.MEMORY_EMBEDDING_MODEL
            resp = await self.client.embed(model=em_model, input=text)
            
            # According to Ollama docs, the response contains "embeddings" (plural)
            # which is a list of embedding vectors
            embeddings = resp.get("embeddings")
            if embeddings and len(embeddings) > 0:
                return embeddings[0]  # Return the first (and usually only) embedding
            else:
                logger.warning(f"No embeddings returned from model {em_model}")
                return None
                
        except Exception as e:
            logger.warning(f"Embedding failed: {e}")
            return None

    async def generate_response(self, prompt: str, system_prompt: Optional[str] = None, options: Optional[dict] = None) -> Optional[str]:
        """Generate a response using the Ollama model."""
        if not self.enabled:
            return None
            
        try:
            # Clean up the prompt - remove Discord mentions
            clean_prompt = self._clean_prompt(prompt)
            
            messages = []
            
            # Use provided system prompt or default
            if system_prompt or self.system_prompt:
                messages.append({
                    'role': 'system',
                    'content': system_prompt or self.system_prompt
                })
            
            messages.append({
                'role': 'user',
                'content': clean_prompt
            })
            
            # Use provided options or default chat options
            response_options = options or config.OLLAMA_CHAT_OPTIONS
            logger.debug(f"Generating response with options: {response_options}, model: {self.model}, messages: {messages}")
            logger.debug(f"Clean prompt: {clean_prompt}")
            
            response = await self.client.chat(
                model=self.model,
                messages=messages,
                options=response_options
            )
            
            return response['message']['content'].strip()
            
        except Exception as e:
            logger.error(f"Failed to generate response: {e}")
            return None
    
    def _clean_prompt(self, prompt: str) -> str:
        """Clean up the prompt by removing Discord mentions and extra whitespace."""
        import re
        
        # Remove Discord user mentions (<@123456789>)
        clean = re.sub(r'<@\d+>', '', prompt)
        
        # Remove Discord role mentions (<@&123456789>)
        clean = re.sub(r'<@&\d+>', '', clean)
        
        # Remove Discord channel mentions (<#123456789>)
        clean = re.sub(r'<#\d+>', '', clean)
        
        # Remove extra whitespace
        clean = ' '.join(clean.split())
        
        return clean.strip()
    
    async def ask(self, prompt: str, use_case: str = "chat") -> Optional[str]:
        """
        Generate a response using just the base system prompt (no appendix).
        
        Args:
            prompt: The user's question/prompt
            use_case: Type of use case for selecting appropriate AI options
                     ('chat', 'mention', 'ask', 'debug', 'introspect')
        """
        if not self.enabled:
            return None
        
        # Select appropriate options based on use case
        options_map = {
            'chat': config.OLLAMA_CHAT_OPTIONS,
            'mention': config.OLLAMA_MENTION_OPTIONS,
            'ask': config.OLLAMA_ASK_OPTIONS, 
            'debug': config.OLLAMA_DEBUG_OPTIONS,
            'introspect': config.OLLAMA_INTROSPECT_OPTIONS
        }
        
        selected_options = options_map.get(use_case, config.OLLAMA_CHAT_OPTIONS)
        
        logger.debug(f"Using {use_case} options: {selected_options}")
        return await self.generate_response(
            prompt=prompt,
            system_prompt=self.system_prompt,
            options=selected_options
        )
    
    async def ask_with_appendix(self, prompt: str, appendix: str, use_case: str = "ask") -> Optional[str]:
        """
        Generate a response using the base system prompt + an appendix.
        
        Args:
            prompt: The user's question/prompt
            appendix: Additional context to append to the system prompt
            use_case: Type of use case for selecting appropriate AI options
                     ('chat', 'mention', 'ask', 'debug', 'introspect')
        """
        if not self.enabled:
            return None
        
        # Combine system prompt with appendix
        combined_system_prompt = f"{self.system_prompt}\n\n--- ADDITIONAL CONTEXT ---\n{appendix}"
        
        # Select appropriate options based on use case
        options_map = {
            'chat': config.OLLAMA_CHAT_OPTIONS,
            'mention': config.OLLAMA_MENTION_OPTIONS,
            'ask': config.OLLAMA_ASK_OPTIONS, 
            'debug': config.OLLAMA_DEBUG_OPTIONS,
            'introspect': config.OLLAMA_INTROSPECT_OPTIONS
        }
        
        selected_options = options_map.get(use_case, config.OLLAMA_ASK_OPTIONS)
        
        logger.debug(f"Using {use_case} options: {selected_options}")
        
        return await self.generate_response(
            prompt=prompt,
            system_prompt=combined_system_prompt,
            options=selected_options
        )

# Global instance
ollama_client = OllamaClient()
