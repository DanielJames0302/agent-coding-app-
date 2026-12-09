
from openai import OpenAI

from app.tools import ToolRegistry



class Agent:
    def __init__(self, model=None, api_key=None, base_url=None, tool_registry: ToolRegistry=None, skill_catalog=None):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.tool_regsitry = tool_registry
        self.model = model
        self.skill_catalog = skill_catalog
    def run(self, initial_message):
        messages = []
        skill_prompt = self.skill_catalog.system_prompt() if self.skill_catalog else None
        if skill_prompt:
            messages.append({"role": "system", "content": skill_prompt})

        user_message = initial_message
        if initial_message.startswith("/") and self.skill_catalog:
            command = initial_message[1:].split(maxsplit=1)[0]
            user_message = self.skill_catalog.skill_resolve(command)

        messages.append({"role": "user", "content": user_message})
        while True:
            chat = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=self.tool_regsitry.get_tools()
            )


            if not chat.choices:
                raise RuntimeError("no choices in response")

            messages.append(chat.choices[0].message)
        
            tool_calls = chat.choices[0].message.tool_calls
            if not tool_calls:
                print(chat.choices[0].message.content)
                break
            for tool_call in tool_calls:
                response = self.tool_regsitry.dispatch(tool_call)
                messages.append(response)

