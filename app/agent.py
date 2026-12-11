
from openai import OpenAI

from app.tools import ToolRegistry



class Agent:
    def __init__(self, model=None, api_key=None, base_url=None, tool_registry: ToolRegistry=None, 
                 skill_catalog=None, command_parser=None, command_invoker=None, lsp_state=None):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.tool_registry = tool_registry
        self.model = model
        self.skill_catalog = skill_catalog
        self.command_parser = command_parser
        self.command_invoker = command_invoker
        self.lsp_state = lsp_state

    def run(self, initial_message):
        messages = []
        skill_prompt = self.skill_catalog.system_prompt() if self.skill_catalog else None
        if skill_prompt:
            messages.append({"role": "system", "content": skill_prompt})

        commands = self.command_parser.parse(initial_message)
        if not commands:
            messages.append({"role": "user", "content": initial_message})
        else:
            for command in commands:
                messages.append({
                    "role": "user",
                    "content": self.command_invoker.invoke(command),
                })
        
        answer = self.run_loop(messages)
        print(answer)

    def run_loop(self, messages: list[dict]) -> str:
        while True:
            if self.lsp_state is not None:
                feedback = self.lsp_state.poll()
                if feedback:
                    for message in reversed(messages):
                        if isinstance(message, dict) and message.get("role") == "tool":
                            message["content"] += "\n\n" + feedback
                            break
            chat = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=self.tool_registry.get_tools()
            )


            if not chat.choices:
                raise RuntimeError("no choices in response")

            messages.append(chat.choices[0].message)
        
            tool_calls = chat.choices[0].message.tool_calls
            if not tool_calls:
                return chat.choices[0].message.content or ""
            for tool_call in tool_calls:
                response = self.tool_registry.dispatch(tool_call)
                messages.append(response)

