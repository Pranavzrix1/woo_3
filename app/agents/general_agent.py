import dspy
from app.agents.base_agent import BaseAgent

class GeneralChat(dspy.Signature):
    """Handle general conversations and questions"""
    user_query = dspy.InputField(desc="The user's general query or question")
    response = dspy.OutputField(desc="A helpful and informative response")

class GeneralAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        self.chat = dspy.ChainOfThought(GeneralChat)
    
    def _parse_memory_query(self, query: str, chat_history: str, memory_context: str) -> str:
        """Parse chat history using LLM to answer memory-related queries"""
        try:
            if not self._ensure_dspy_configured():
                return "I'm having trouble accessing our conversation history right now."
            
            prompt = f"""
            Parse this chat history to answer the user's question: "{query}"
            
            Chat History:
            {chat_history}
            
            Instructions:
            - Extract relevant information like user's name, preferences, products they searched for
            - Answer the specific question asked
            - Be conversational and helpful
            - If information isn't available, say so politely
            
            Question: {query}
            """
            
            result = self.chat(user_query=prompt)
            return result.response
            
        except Exception as e:
            return "I'm having trouble processing your request right now. Please try again later."
    
    async def process(self, query: str, conversation_history: list = None, memory_context: str = "", chat_history: str = "") -> str:
        """Process general queries with full context"""
        try:
            # Check if this is a memory/history query
            query_lower = query.lower()
            memory_patterns = ["searched before", "asked before", "previous", "what did i", 
                             "search history", "what products i", "my name", "what color i like"]
            
            is_memory_query = any(pattern in query_lower for pattern in memory_patterns)
            
            if is_memory_query and chat_history:
                # Parse chat history for relevant information
                return self._parse_memory_query(query, chat_history, memory_context)
            
            if not self._ensure_dspy_configured():
                return "I'm having trouble processing your request right now. Please try again later."
            
            context = ""
            if chat_history:
                context += f"Chat History: {chat_history}\n\n"
            if memory_context:
                context += f"User History: {memory_context}\n\n"
            if conversation_history:
                recent = conversation_history[-50:]
                valid_msgs = [msg for msg in recent if isinstance(msg, dict) and msg.get('content')]
                if valid_msgs:
                    context += "Previous conversation:\n" + "\n".join([f"{msg.get('role', 'user')}: {msg['content']}" for msg in valid_msgs]) + "\n\n"
            
            result = self.chat(user_query=context + f"Current question: {query}")
            return result.response
        except Exception as e:
            return "I'm having trouble processing your request right now. Please try again later."
