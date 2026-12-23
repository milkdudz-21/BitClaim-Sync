# BitClaim Sync

Windows planner for BitCraft Online settlements. Compare research and building costs with public storage, find the containers holding a material, and copy a shortage list to your team. Plans are local and read-only with respect to the game.

## Run

Download [BitClaimSync.exe](https://github.com/milkdudz-21/BitClaim-Sync/releases/latest/download/BitClaimSync.exe) for Windows x64. The standalone build is unsigned. Internet access to [Bitjita](https://bitjita.com/docs/api) is required.

1. Type a claim name and press Enter or Search. Select the matching region if several names match. The first available settlement upgrade is preferred for a new plan.
2. Add research or load the building catalog, select a building and quantity, and add it. Remove a selected goal to recalculate. Locked goals are forecasts. Check in-game unlock conditions and alternative paths.
3. Select a row to see storage locations. Hover over long text for details. Use Break into ingredients on a missing item to plan whole batches of a guaranteed recipe. Repeat for deeper ingredients. Collapse a recipe or reset all expansions to return to direct requirements.
4. Shortages only hides covered lines. Copy list places the research order and missing amounts on the clipboard. Craft rows are planned outputs, so avoid buying both outputs and ingredients.
5. Sync now updates public stock and research. Reopening refreshes the last claim. Each claim has independent goals and recipe selections in %LOCALAPPDATA%/BitClaimSync/plans.json. Enter submits the focused search. No global shortcuts.

## Follow an upgrade from start to finish

Open **My tasks** for the complete numbered sequence. Stage 1 collects missing resources and trade goods. Later stages group independent crafts that can be done together. Research prerequisites follow in sequence, then planned buildings. Stock already covering a requirement removes that work. The planner chooses one production path and combines shared shortages, so a material needed by several goals appears once.

- Select a row to see how to obtain the material, earlier step numbers it depends on and which later steps use it. Hover over long details for the full list.
- Choose a stage to focus on one part of the plan. **My skills only** hides team steps. Gather and Craft show your own matches in plan order. Original numbers stay the same across filters for a given plan. Syncing inventory or changing goals can renumber the plan.
- Mint actions match the focused character. Gold marks team work, claim actions or unverified requirements. Scan indicates a missing lookup. Source indicates a material without a supported production route. Copy list includes stage headings and the visible numbered steps.

## Match tasks to a player

Enter an exact character name under Focus player and press Enter or Load skills. The first ingredient scan can take several minutes. The selector near Scan ingredients switches among Claim plan, My tasks, Gather, Craft, Skill levels and Inventory. The personal views compare every reported level requirement with the focused player. Missing skill data never qualifies a task as a personal match. Changing the player switches the inventory too.

- Select a task for its source, yield chance or station, tool and inputs. Hover for long details. You / Min shows current versus required skill. Gather quantities are shortages, not guaranteed yields. Craft steps show either prerequisite numbers or inputs in stock. Skill checks exclude access, equipped tools, knowledge and station availability.
- The personal plan explores ingredient branches automatically, even through work that needs another specialist. It picks one guaranteed non-unpacking recipe with the fewest input stacks and stops at gathering sources. Alternative methods may exist. Manual expansions take priority. Scans run up to 40 levels and 55 new item lookups at a time. Repeat Scan ingredients for unchecked tasks or after changing goals. Cargo stays a direct requirement. Local recipe lookups are reused for 24 hours.
- Inventory shows materials by source. Filter by name and select a row to locate stacks. The checkboxes recalculate all views. Bags includes the player inventory and wallet. House includes the focused character’s returned home containers, even outside the selected claim. Claim includes reported claim buildings. Duplicate container IDs count once. Toolbelts, private settlement stashes, personal caches and locked slots are excluded. Claim supplies remain a separate balance regardless of storage filters.
- Sync now reloads skills, personal stock and the claim. Saved skills are labeled if unavailable. Inventory is read at runtime. The local plan stores the player name, ID, skill levels, goals and selected recipes. Review copied lists before sharing, especially inventory locations.

## Scope

Coverage counts fully stocked material lines. Supplies include the full reserve before upkeep. Public data may lag or omit storage. Empty inventories count as zero. Unlocked slots are counted even when access is restricted or materials are reserved. Construction deposits, worker time, skills, tools, bonus yields and byproducts are excluded. Recipes are saved snapshots. Re-add buildings and reset recipes after game balance changes. This version has manual sync and clipboard sharing, without a team server.

## Development

Use Windows x64 and Python 3.13 in a clean environment. Run in PowerShell from this folder.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest
python app.py
.\build.ps1
~~~

The build writes dist/BitClaimSync.exe. The UI uses PySide6. This independent fan project uses Bitjita public data and was inspired by [BitCraft Sync](https://bitcraftsync.app/).

## Screenshots

All examples use sample storage and a fictional settlement.

![Start](screenshots/start.png)

Search for a claim and choose its region.

![Plan](screenshots/plan.png)

Compare the settlement upgrade with stock and claim supplies.

![Craft](screenshots/craft.png)

The research shortfall determines the number of batches and ingredients.

![Shortages](screenshots/shortages.png)

Filter to outstanding quantities before copying the list.

![Construction](screenshots/building.png)

Combine a building and settlement research in one plan.

![Personal tasks](screenshots/tasks.png)

The full upgrade sequence starts with shared gathering needs.

![My skills only](screenshots/mine.png)

Filter to personal contributions while keeping the original step numbers.

![Craft stage](screenshots/stage.png)

One stage groups independent crafts.

![Final stage](screenshots/finish.png)

The last research step lists supplies and material costs.

![Gathering](screenshots/gather.png)

Gathering sources and reported skill thresholds.

![Crafting](screenshots/workshop.png)

Crafting work and input shortages.

![Levels](screenshots/skills.png)

Sample player levels used for comparison.

![Inventory](screenshots/inventory.png)

Material totals split by bags, home and settlement.
