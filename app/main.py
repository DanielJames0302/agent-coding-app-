import argparse
import os


from app import lsp_client
from app.lsp_state import LSPState
from app.agent import Agent
from app.skills import SkillCatalog, SkillCommandParser, SkillInvoker
from app.tools import BashTool, LSPTool, ReadTool, SkillTool, ToolRegistry, WriteTool

# CodeCrafters sets OPENROUTER_API_KEY and OPENROUTER_BASE_URL when it runs your tests.
# To run your program locally, set OPENROUTER_API_KEY to your own OpenRouter key.
API_KEY = os.getenv("OPENROUTER_API_KEY")
BASE_URL = os.getenv("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")

# CodeCrafters sets OPENROUTER_MODEL to anthropic/claude-haiku-4.5 when it runs your tests. Locally, you can set it to any model.
MODEL = os.getenv("OPENROUTER_MODEL", default="anthropic/claude-haiku-4.5")


def build_tools() -> ToolRegistry:
    read_tool = ReadTool()
    write_tool = WriteTool()
    bash_tool = BashTool()
    tool_registry = ToolRegistry()
    tool_registry.register(read_tool)
    tool_registry.register(write_tool)
    tool_registry.register(bash_tool)
    return tool_registry

def main():
    p = argparse.ArgumentParser()
    p.add_argument("-p", required=True)
    args = p.parse_args()

    if not API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set. CodeCrafters sets it when you run `codecrafters test` or `codecrafters submit`. To run your program directly, set it to your own OpenRouter key.")

    catalog = SkillCatalog()
    skill_invoker = SkillInvoker(catalog)
    tool_registry = build_tools()
    client = lsp_client.LSPClient.from_environment()
    lsp_state = LSPState(client) if client is not None else None
    tool_registry.lsp_state = lsp_state
    agent = Agent(model=MODEL, api_key=API_KEY, base_url=BASE_URL, 
                  tool_registry=tool_registry, 
                  skill_catalog=catalog,
                  command_parser=SkillCommandParser(catalog),
                  command_invoker=skill_invoker,
                  lsp_state=lsp_state)
    tool_registry.register(SkillTool(skill_invoker, agent.run_loop))
   
    if lsp_state is not None:
        tool_registry.register(LSPTool(lsp_state))
    agent.run(args.p)

    
  


if __name__ == "__main__":
    main()
