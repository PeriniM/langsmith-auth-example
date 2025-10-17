from langchain_auth import Client as AuthClient
from dotenv import load_dotenv
import asyncio
import os
import httpx

load_dotenv(override=True)

def create_client():
    """Create and return an authenticated LangSmith client."""
    api_key = os.getenv("LANGSMITH_API_KEY")
    if not api_key:
        raise ValueError("LANGSMITH_API_KEY environment variable is required")
    return AuthClient(api_key=api_key)

async def list_oauth_providers():
    """List available OAuth providers."""
    client = create_client()
    providers = await client.list_oauth_providers()
    return providers

async def authenticate_user(provider_id, scopes, user_id, agent_scoped=False):
    """Authenticate a user with the specified provider."""
    client = create_client()
    auth_result = await client.authenticate(
        provider=provider_id,
        scopes=scopes,
        user_id=user_id,
        agent_scoped=agent_scoped
    )
    return auth_result

async def wait_for_auth_completion(client, auth_id):
    """Wait for OAuth completion and return the token."""
    completed_auth = await client.wait_for_completion(auth_id)
    return completed_auth.token

async def list_github_repositories(token):
    """List GitHub repositories using the OAuth token."""
    headers = {
        'Authorization': f'token {token}',
        'Accept': 'application/vnd.github.v3+json',
        'User-Agent': 'LangSmith-Auth-Example'
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.get(
            'https://api.github.com/user/repos',
            headers=headers,
            params={'per_page': 100, 'sort': 'updated'}  # Get up to 100 repos, sorted by update time
        )
        
        if response.status_code == 200:
            repositories = response.json()
            return repositories
        else:
            raise Exception(f"Failed to retrieve repositories: {response.status_code} - {response.text}")

def print_repositories(repositories):
    """Print repository information in a formatted way."""
    if not repositories:
        print("No repositories found.")
        return
    
    print(f"\nFound {len(repositories)} repositories:")
    print("-" * 80)
    
    for repo in repositories:
        print(f"📁 {repo['name']}")
        print(f"   Description: {repo['description'] or 'No description'}")
        print(f"   URL: {repo['html_url']}")
        print(f"   Language: {repo['language'] or 'Not specified'}")
        print(f"   Stars: {repo['stargazers_count']}")
        print(f"   Private: {'Yes' if repo['private'] else 'No'}")
        print(f"   Updated: {repo['updated_at']}")
        print()

async def main():
    """Main function to run authentication examples."""
    try:
        print("=== LangSmith Authentication Example ===\n")
        
        # List OAuth providers
        print("1. Listing OAuth providers...")
        providers = await list_oauth_providers()
        print(f"Available providers: {providers}\n")
        
        # Example authentication with proper scopes for GitHub
        print("2. Attempting GitHub authentication...")
        print("Note: Replace 'your_actual_user_id' with your actual user ID")
        
        # Use proper GitHub scopes for repository access
        auth_result = await authenticate_user(
            provider_id="agent-auth-github",
            scopes=["repo", "user"],  # 'repo' for private repos, 'user' for user info
            user_id="your_actual_user_id",  # Replace with your actual user ID
            agent_scoped=False
        )
        
        print(f"Authentication result: {auth_result}")
        
        # Handle the authentication flow
        if auth_result.needs_auth:
            print(f"\n🔐 OAuth authentication required!")
            print(f"Please complete authentication at: {auth_result.auth_url}")
            print("\nAfter completing authentication, the script will automatically continue...")
            
            # Wait for OAuth completion
            client = create_client()
            token = await wait_for_auth_completion(client, auth_result.auth_id)
            print("✅ Authentication completed successfully!")
            
        else:
            token = auth_result.token
            print("✅ Using existing token")
        
        # Now use the token to list GitHub repositories
        print("\n3. Fetching GitHub repositories...")
        repositories = await list_github_repositories(token)
        print_repositories(repositories)
        
        print("🎉 Authentication and repository listing completed successfully!")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        print("\nTroubleshooting tips:")
        print("- Make sure you have set LANGSMITH_API_KEY in your environment")
        print("- Replace 'your_actual_user_id' with your actual user ID")
        print("- Ensure you have the necessary GitHub permissions")

if __name__ == "__main__":
    asyncio.run(main())