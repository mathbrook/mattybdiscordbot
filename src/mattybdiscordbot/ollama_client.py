"""
LangChain-powered Ollama client for Discord bot AI responses.
Provides chat models, embeddings, and memory management using LangChain.
"""

import logging
import re
from typing import Optional, List, Dict, Any

from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_core.prompts import ChatPromptTemplate, SystemMessagePromptTemplate, HumanMessagePromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableSequence
from langchain_community.chat_message_histories import ChatMessageHistory
from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.runnables.history import RunnableWithMessageHistory

from . import config

logger = logging.getLogger("mattybdiscordbot.ollama")

class LangChainOllamaClient:
    def __init__(self):
        self.enabled = config.OLLAMA_ENABLED
        self.host = config.OLLAMA_HOST
        self.model = config.OLLAMA_MODEL
        self.system_prompt = config.OLLAMA_SYSTEM_PROMPT
        
        # Initialize LangChain components
        if self.enabled:
            try:
                # Chat model for text generation
                self.chat_model = ChatOllama(
                    base_url=self.host,
                    model=self.model,
                    temperature=0.9,
                    num_predict=200,
                )
                
                # Embeddings model
                self.embeddings = OllamaEmbeddings(
                    base_url=self.host,
                    model=config.MEMORY_EMBEDDING_MODEL,
                )
                
                # Output parser
                self.parser = StrOutputParser()
                
                # Store for chat histories (simple in-memory for now)
                self.chat_histories: Dict[str, BaseChatMessageHistory] = {}
                
                logger.info(f"LangChain Ollama client initialized with model {self.model}")
                
            except Exception as e:
                logger.error(f"Failed to initialize LangChain Ollama client: {e}")
                self.enabled = False
    
    def get_chat_history(self, session_id: str) -> BaseChatMessageHistory:
        """Get or create chat history for a session."""
        if session_id not in self.chat_histories:
            self.chat_histories[session_id] = ChatMessageHistory()
        return self.chat_histories[session_id]
    
    async def check_connection(self) -> bool:
        """Check if Ollama is running and accessible."""
        if not self.enabled:
            return False
            
        try:
            # Simple test with LangChain
            test_response = await self.chat_model.ainvoke("Hello")
            if test_response:
                logger.info(f"Connected to Ollama via LangChain at {self.host}")
                return True
            return False
        except Exception as e:
            logger.warning(f"Failed to connect to Ollama via LangChain: {e}")
            return False
    
    async def check_model(self) -> bool:
        """Check if the specified models are available."""
        if not self.enabled:
            return False
            
        try:
            # Test both chat and embedding models
            chat_test = await self.chat_model.ainvoke("test")
            embed_test = await self.embeddings.aembed_query("test")
            
            if chat_test and embed_test:
                logger.info(f"Models {self.model} and {config.MEMORY_EMBEDDING_MODEL} are available")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to verify models: {e}")
            return False
    
    async def embed(self, text: str, model: Optional[str] = None) -> Optional[List[float]]:
        """Get an embedding vector for text using LangChain."""
        if not self.enabled:
            return None
        try:
            # Use the configured embeddings model
            embedding_vector = await self.embeddings.aembed_query(text)
            return embedding_vector
            
        except Exception as e:
            logger.warning(f"Embedding failed: {e}")
            return None
    
    def _clean_prompt(self, prompt: str) -> str:
        """Clean up the prompt by removing Discord mentions and extra whitespace."""
        # Remove Discord user mentions (<@123456789>)
        clean = re.sub(r'<@\d+>', '', prompt)
        
        # Remove Discord role mentions (<@&123456789>)
        clean = re.sub(r'<@&\d+>', '', clean)
        
        # Remove Discord channel mentions (<#123456789>)
        clean = re.sub(r'<#\d+>', '', clean)
        
        # Remove extra whitespace
        clean = ' '.join(clean.split())
        
        return clean.strip()
    
    def _get_model_options(self, use_case: str) -> Dict[str, Any]:
        """Get model options based on use case."""
        options_map = {
            'chat': config.OLLAMA_CHAT_OPTIONS,
            'mention': config.OLLAMA_MENTION_OPTIONS,
            'ask': getattr(config, 'OLLAMA_ASK_OPTIONS', config.OLLAMA_CHAT_OPTIONS),
            'debug': getattr(config, 'OLLAMA_DEBUG_OPTIONS', config.OLLAMA_CHAT_OPTIONS),
            'introspect': getattr(config, 'OLLAMA_INTROSPECT_OPTIONS', config.OLLAMA_CHAT_OPTIONS)
        }
        
        return options_map.get(use_case, config.OLLAMA_CHAT_OPTIONS)
    
    def _create_chat_model_for_use_case(self, use_case: str) -> ChatOllama:
        """Create a ChatOllama instance with specific options for the use case."""
        options = self._get_model_options(use_case)
        
        return ChatOllama(
            base_url=self.host,
            model=self.model,
            **options  # Unpack the options (temperature, num_predict, etc.)
        )
    
    async def ask(self, prompt: str, use_case: str = "chat") -> Optional[str]:
        """
        Generate a response using just the base system prompt (no appendix).
        
        Args:
            prompt: The user's question/prompt
            use_case: Type of use case for selecting appropriate AI options
        """
        if not self.enabled:
            return None
        
        try:
            # Clean the prompt
            clean_prompt = self._clean_prompt(prompt)
            
            # Create prompt template
            prompt_template = ChatPromptTemplate.from_messages([
                SystemMessagePromptTemplate.from_template(self.system_prompt),
                HumanMessagePromptTemplate.from_template("{input}")
            ])
            
            # Get model with use case specific options
            chat_model = self._create_chat_model_for_use_case(use_case)
            
            # Create the chain
            chain = prompt_template | chat_model | self.parser
            
            # Generate response
            logger.debug(f"Generating response for use case: {use_case}")
            response = await chain.ainvoke({"input": clean_prompt})
            
            return response.strip() if response else None
            
        except Exception as e:
            logger.error(f"Failed to generate response: {e}")
            return None
    
    async def ask_with_appendix(self, prompt: str, appendix: str, use_case: str = "ask") -> Optional[str]:
        """
        Generate a response using the base system prompt + an appendix.
        
        Args:
            prompt: The user's question/prompt
            appendix: Additional context to append to the system prompt
            use_case: Type of use case for selecting appropriate AI options
        """
        if not self.enabled:
            return None
        
        try:
            # Clean the prompt
            clean_prompt = self._clean_prompt(prompt)
            
            # Combine system prompt with appendix
            combined_system_prompt = f"{self.system_prompt}\n\n--- ADDITIONAL CONTEXT ---\n{appendix}"
            
            # Create prompt template with appendix
            prompt_template = ChatPromptTemplate.from_messages([
                SystemMessagePromptTemplate.from_template(combined_system_prompt),
                HumanMessagePromptTemplate.from_template("{input}")
            ])
            
            # Get model with use case specific options
            chat_model = self._create_chat_model_for_use_case(use_case)
            
            # Create the chain
            chain = prompt_template | chat_model | self.parser
            
            # Generate response
            logger.debug(f"Generating response with appendix for use case: {use_case}")
            response = await chain.ainvoke({"input": clean_prompt})
            
            return response.strip() if response else None
            
        except Exception as e:
            logger.error(f"Failed to generate response with appendix: {e}")
            return None
    
    async def ask_with_memory(self, prompt: str, session_id: str, use_case: str = "chat") -> Optional[str]:
        """
        Generate a response with conversation memory using LangChain's history.
        
        Args:
            prompt: The user's question/prompt  
            session_id: Unique identifier for the conversation session
            use_case: Type of use case for selecting appropriate AI options
        """
        if not self.enabled:
            return None
            
        try:
            # Clean the prompt
            clean_prompt = self._clean_prompt(prompt)
            
            # Create prompt template
            prompt_template = ChatPromptTemplate.from_messages([
                SystemMessagePromptTemplate.from_template(self.system_prompt),
                ("placeholder", "{chat_history}"),
                HumanMessagePromptTemplate.from_template("{input}")
            ])
            
            # Get model with use case specific options
            chat_model = self._create_chat_model_for_use_case(use_case)
            
            # Create chain with memory
            chain = prompt_template | chat_model | self.parser
            
            # Wrap with message history
            chain_with_history = RunnableWithMessageHistory(
                chain,
                lambda session_id: self.get_chat_history(session_id),
                input_messages_key="input",
                history_messages_key="chat_history",
            )
            
            # Generate response with memory
            logger.debug(f"Generating response with memory for session {session_id}")
            response = await chain_with_history.ainvoke(
                {"input": clean_prompt},
                {"configurable": {"session_id": session_id}}
            )
            
            return response.strip() if response else None
            
        except Exception as e:
            logger.error(f"Failed to generate response with memory: {e}")
            return None
    
    def clear_memory(self, session_id: str) -> None:
        """Clear conversation memory for a session."""
        if session_id in self.chat_histories:
            self.chat_histories[session_id].clear()
            logger.info(f"Cleared memory for session {session_id}")
    
    def get_memory_summary(self, session_id: str) -> Dict[str, Any]:
        """Get summary of conversation memory for a session."""
        if session_id not in self.chat_histories:
            return {"messages": 0, "tokens_estimate": 0}
        
        history = self.chat_histories[session_id]
        messages = history.messages
        
        # Rough token estimate (4 chars per token)
        total_chars = sum(len(msg.content) for msg in messages)
        tokens_estimate = total_chars // 4
        
        return {
            "messages": len(messages),
            "tokens_estimate": tokens_estimate,
            "last_message": messages[-1].content[:100] if messages else None
        }

# Global instance - keeping same interface for compatibility
ollama_client = LangChainOllamaClient()
