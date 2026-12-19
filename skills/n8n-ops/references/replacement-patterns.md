# Replacement patterns

Change a copy of the workflow first. Node names stay the same when you swap the node type, because connections point at node names, not ids.

## Execute Command (disabled by default since 2.0)

Choose one, in this order:

1. **A native node does the job** (Read/Write Files from Disk, HTTP Request, a service node). Prefer it.
2. **A small HTTP bridge.** A tiny service on the host or in a sibling container runs the fixed commands, and n8n calls it with the HTTP Request node. The bridge listens on localhost or a private Docker network only, exposes one endpoint per command (no free-form command from n8n), and checks a shared token. n8n stays free of shell access.

   ```json
   {
     "type": "n8n-nodes-base.httpRequest",
     "typeVersion": 4.2,
     "parameters": {
       "method": "POST",
       "url": "http://bridge:8790/run/backup-report",
       "sendBody": true,
       "specifyBody": "json",
       "jsonBody": "={{ JSON.stringify({ day: $json.day }) }}"
     }
   }
   ```

3. **Keep the node knowingly:** set `NODES_EXCLUDE=[]` on the n8n container (the 2.0 page names this path). The node then runs commands inside the n8n container with the rights of the n8n user. Say that to the user in one sentence and let them decide.

## Function, Function Item

Code node. Function becomes mode "Run Once for All Items", Function Item becomes "Run Once for Each Item". Keep the name, move the code, replace `items[0].json` style access with the Code node syntax of the chosen mode (`$input.all()` or `$input.item`).

## Cron, Interval

Schedule Trigger with the same rule.

## Item Lists

One node per operation: Split Out, Aggregate, Sort, Limit, Remove Duplicates, Summarize.

## Read and Write Binary File, Read PDF, Convert to/from binary data

Read/Write Files from Disk, Extract from File (operation Extract From PDF), Convert to File, Extract from File.

## Workflow Trigger

n8n Trigger node.

## Expressions

`$getPairedItem` becomes `$('<node>').item`, `.itemMatching(i)` or `.pairedItem(i)`. `$evaluateExpression()` in a Code node: evaluate the expression in a Set node before it.

## After every change

Export the workflow, run `readiness --from-files` on the export, run the workflow once with test data, then activate.
