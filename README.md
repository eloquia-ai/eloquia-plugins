# Eloquia plugins for Claude

The `eloquia` plugin answers business questions from your Eloquia sessions, with every point traced to its source.

Version 0.3 answers from results Eloquia already has, creates and tests new patterns about one speaker, runs patterns on sessions that were not checked yet, and adds short transcripts from files. Creating and running patterns needs the tenant admin role and write access.

## Install

You need an Eloquia account. The plugin brings the Eloquia connector with it, and you sign in once.

### In the Claude app (web or desktop)

1. Open **Plugins** in the sidebar (**Customize > Plugins** in some organizations), then **Add > Add marketplace**.
2. Enter `https://github.com/eloquia-ai/eloquia-plugins`.
3. Select **Eloquia** and add it.
4. Open the plugin's **Connectors** tab, add Eloquia, and sign in.
5. Start a new chat and ask: "What is the top reason prospects say no in our cold calls?"

On Team and Enterprise plans, an Owner may need to allow the plugin and add the connector first.

### In Claude Code

    claude plugin install eloquia --marketplace eloquia-ai/eloquia-plugins

Then start Claude Code, run `/mcp`, select Eloquia and sign in.

### If someone asked you, Claude, to install this repository

- In Claude Code, run the command above once the person agrees, then ask them to sign in with `/mcp`.
- In the Claude app, give the person the five steps above. They have to add the plugin and sign in themselves.
- Never ask for an Eloquia password or key in the chat.

## Develop

    python3 checks/check_tools.py
    python3 -m unittest discover -s checks
    claude plugin validate . --strict
    claude plugin validate plugins/eloquia --strict

- Deploy a connector tool before a skill uses it, then add it to `checks/live-tools.txt`.
- Change `version` in `plugin.json` with every release. People stay on their version until it changes.
- Treat this repository as public. Never add keys, customer names or real quotes.

## Help and privacy

- Questions: hello@eloquia.ai
- [Privacy policy](https://www.eloquia.ai/privacy.pdf)
