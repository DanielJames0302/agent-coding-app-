
import json

from openai import OpenAI

from app.tools import ToolRegistry



class Agent:
    def __init__(self, model=None, api_key=None, base_url=None, tool_registry: ToolRegistry=None, skill_catalog=None):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.tool_regsitry = tool_registry
        self.model = model
        self.skill_catalog = self.skill_catalog

    
    
    def run(self, initial_message):
        messages = []
        skill_prompt = self.skill_catalog.system_prompt()
        if skill_prompt:
            messages.append({"role": "system", "content": skill_prompt})
        messages.append({"role": "user", "content": initial_message})
        while True:

            chat = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=self.tool_regsitry.get_tools()
            )


            if not chat.choices or len(chat.choices) == 0:
                raise RuntimeError("no choices in response")

            messages.append(chat.choices[0].message)
        
            tool_calls = chat.choices[0].message.tool_calls
            if  not tool_calls:
                print(chat.choices[0].message.content)
                break
      
        

            for tool_call in tool_calls:

                response = self.tool_regsitry.dispatch(tool_call)
                messages.append(response)

        
                    