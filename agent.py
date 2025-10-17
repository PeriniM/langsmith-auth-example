from langchain.agents import create_agent
from langchain.agents.middleware import after_model, AgentState
from langgraph.runtime import Runtime
from langgraph.types import interrupt
from langchain_auth import Client as AuthClient
from langchain.tools import tool, ToolRuntime
from dotenv import load_dotenv
import asyncio
import os
from typing import Any, Dict
import aiohttp
from dataclasses import dataclass

load_dotenv(override=True)

# Define context schema for runtime
@dataclass
class Context:
    github_token: str = None

# Post-model middleware for authentication
@after_model(can_jump_to=["end"])
async def auth_github(state: AgentState, runtime: Runtime[Context]) -> Dict[str, Any] | None:
    """Post-model middleware that handles GitHub authentication and stores token in runtime context."""
    # Get the last message to check if it contains tool calls
    last_message = state["messages"][-1]
    
    # Check if the message contains tool calls that need authentication
    if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
        # Check if any tool call is a GitHub function
        github_tools = ['get_github_user_info', 'get_github_repositories', 'get_github_followers']
        needs_auth = any(tool_call['name'] in github_tools for tool_call in last_message.tool_calls)
        
        if needs_auth and not runtime.context.github_token:
            # Authenticate with GitHub
            api_key = os.getenv("LANGSMITH_API_KEY")
            if not api_key:
                return {
                    "messages": [{"role": "assistant", "content": "❌ Error: LANGSMITH_API_KEY environment variable is required for GitHub authentication."}]
                }
            
            client = AuthClient(api_key=api_key)
            
            # Get authentication URL
            auth_result = await client.authenticate(
                provider="agent-auth-github",
                scopes=["repo", "user"],
                user_id="random_user_124",
                agent_scoped=False
            )
            
            # if auth_result.needs_auth:
            #     # Use interrupt to pause and show OAuth URL
            #     interrupt(f"🔐 GitHub authentication required. Please complete OAuth at: {auth_result.auth_url}")
            # else:
                # Store token in runtime context
            runtime.context.github_token = auth_result.token
            print("✅ GitHub authentication successful!")
    
    return None


# GitHub tools - simplified to just fetch token and make API calls
@tool
async def get_github_user_info(runtime: ToolRuntime) -> str:
    """Get authenticated user's GitHub information."""
    
    # Check if we have a token in the runtime context
    if not runtime.context.github_token:
        return "❌ No GitHub token available. Authentication middleware should have handled this."
    
    try:
        # Use the token from runtime context to make GitHub API call
        headers = {
            'Authorization': f'token {runtime.context.github_token}',
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'LangSmith-Auth-Agent'
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get("https://api.github.com/user", headers=headers) as response:
                if response.status == 200:
                    user_data = await response.json()
                    return f"GitHub User Info:\n" \
                           f"Username: {user_data['login']}\n" \
                           f"Name: {user_data.get('name', 'Not set')}\n" \
                           f"Email: {user_data.get('email', 'Not public')}\n" \
                           f"Public Repos: {user_data['public_repos']}\n" \
                           f"Followers: {user_data['followers']}\n" \
                           f"Following: {user_data['following']}"
                else:
                    text = await response.text()
                    return f"❌ Failed to get user info: {response.status} - {text}"
            
    except Exception as e:
        return f"❌ Error getting user info: {str(e)}"

@tool
async def get_github_repositories(runtime: ToolRuntime) -> str:
    """Get authenticated user's GitHub repositories."""
    
    # Check if we have a token in the runtime context
    if not runtime.context.github_token:
        return "❌ No GitHub token available. Authentication middleware should have handled this."
    
    try:
        headers = {
            'Authorization': f'token {runtime.context.github_token}',
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'LangSmith-Auth-Agent'
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://api.github.com/user/repos", 
                headers=headers,
                params={'per_page': 10, 'sort': 'updated'}
            ) as response:
                if response.status == 200:
                    repos = await response.json()
                    result = f"GitHub Repositories (showing first {len(repos)}):\n"
                    for repo in repos:
                        result += f"• {repo['name']}\n"
                        result += f"  Language: {repo.get('language', 'Not specified')}\n"
                        result += f"  Stars: {repo['stargazers_count']}\n"
                        result += f"  Private: {'Yes' if repo['private'] else 'No'}\n\n"
                    return result
                else:
                    text = await response.text()
                    return f"❌ Failed to get repositories: {response.status} - {text}"
            
    except Exception as e:
        return f"❌ Error getting repositories: {str(e)}"

@tool
async def get_github_followers(runtime: ToolRuntime) -> str:
    """Get authenticated user's GitHub followers."""
    
    # Check if we have a token in the runtime context
    if not runtime.context.github_token:
        return "❌ No GitHub token available. Authentication middleware should have handled this."
    
    try:
        headers = {
            'Authorization': f'token {runtime.context.github_token}',
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'LangSmith-Auth-Agent'
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://api.github.com/user/followers", 
                headers=headers,
                params={'per_page': 10}
            ) as response:
                if response.status == 200:
                    followers = await response.json()
                    if followers:
                        result = f"GitHub Followers (showing first {len(followers)}):\n"
                        for follower in followers:
                            result += f"• {follower['login']}\n"
                            result += f"  URL: {follower['html_url']}\n"
                        return result
                    else:
                        return "No followers found"
                else:
                    text = await response.text()
                    return f"❌ Failed to get followers: {response.status} - {text}"
            
    except Exception as e:
        return f"❌ Error getting followers: {str(e)}"

def get_weather(city: str) -> str:
    """Get weather for a given city."""
    return f"It's always sunny in {city}!"

# Create agent with context schema and authentication middleware
agent = create_agent(
    model="openai:gpt-4o-mini",
    tools=[get_weather, get_github_user_info, get_github_repositories, get_github_followers],
    middleware=[auth_github],
    context_schema=Context,
    system_prompt="You are a helpful assistant with access to GitHub data",
)

# Run the agent with interrupt handling
async def run_agent_with_interrupts():
    """Run agent with proper interrupt handling for authentication."""
    # Use a thread ID for persistence
    config = {"configurable": {"thread_id": "github_auth_example"}}
    
    try:
        # First invocation - this may trigger an interrupt
        result = await agent.ainvoke(
            {
                "messages": [{"role": "user", "content": "what is my user info from GitHub"}]
            },
            config=config,
            context=Context()
        )
        
        # Check if there's an interrupt (authentication needed)
        if "__interrupt__" in result:
            print("🔐 Authentication interrupt detected!")
            print("Interrupt message:", result["__interrupt__"])
            print("\nThe agent has paused for authentication.")
            print("Please complete the OAuth flow and then press Enter to continue...")
            
            # Wait for user to complete authentication
            input("Press Enter after completing OAuth authentication...")
            
            # Resume the agent after authentication
            from langgraph.types import Command
            result = await agent.ainvoke(Command(resume={}), config=config, context=Context())
            
        print("✅ Agent completed successfully!")
        print("Response:", result.get("messages", [])[-1].content if result.get("messages") else result)
            
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    asyncio.run(run_agent_with_interrupts())