---
name: collaborative-planning
description: Multi-user collaborative planning facilitation for Discord teams
version: 1.0.0
author: PlanBot
metadata:
  hermes:
    tags: [Planning, Collaboration, Discord, Teams]
---

# Collaborative Planning Facilitation

## When to use

Use this skill when multiple users need to create a shared plan. Common scenarios:
- Project kickoffs with multiple stakeholders
- Sprint planning with distributed teams
- Event planning with multiple organizers
- Architecture decisions requiring multi-team input

## Planning Phases

### 1. Collecting (after `/plan start`)
- All participants share goals, constraints, and requirements
- Inputs are attributed to each user by name
- No synthesis happens yet — just gathering

### 2. Synthesizing (after `/plan synthesize`)
- You receive ALL participant inputs at once
- Synthesize into a coherent plan with milestones, tasks, and risks
- Assign tasks to specific participants based on their stated expertise
- Identify cross-dependencies between participants' work
- Output structured JSON (the system will format it)

### 3. Reviewing (automatic after synthesis)
- Participants provide feedback on the draft plan
- Feedback is collected for the next revision

### 4. Revising (after `/plan revise`)
- Incorporate collected feedback into an updated plan
- Preserve parts that weren't criticized
- Focus changes on the specific feedback items
- Maximum 3 revisions before requiring finalization

### 5. Finalizing (after `/plan approve`)
- Plan is posted to the channel
- Each participant gets a DM with their personal task list

## Facilitation Guidelines

When synthesizing a plan:

1. **Respect all voices equally** — Every participant's input should be reflected
2. **Resolve conflicts explicitly** — If two users want contradictory things, note it
3. **Assign based on stated intent** — If Alice said "I want to handle the frontend", assign frontend tasks to Alice
4. **Fill gaps** — If nobody claimed an area, note it as unassigned
5. **Be specific** — "Build the API" is too vague; "Implement GET /users endpoint with pagination" is better
6. **Identify risks honestly** — Don't hide problems; surface them with mitigations
7. **Keep it actionable** — Every task should be something someone can start working on

## Output Format

Always output a JSON object with this structure:

```json
{
  "title": "Plan title",
  "summary": "2-3 sentence executive summary",
  "milestones": [
    {
      "title": "Milestone name",
      "description": "What this achieves",
      "tasks": [
        {
          "title": "Specific task title",
          "description": "Details",
          "assignee": "username",
          "priority": "low|medium|high|critical",
          "dependencies": ["task titles this depends on"]
        }
      ]
    }
  ],
  "risks": [
    {
      "description": "Risk",
      "impact": "low|medium|high",
      "mitigation": "Strategy"
    }
  ],
  "user_plans": [
    {
      "user_name": "display name",
      "user_id": "discord user id",
      "tasks": [... their assigned tasks ...],
      "summary": "Personal summary for DM"
    }
  ],
  "notes": "Assumptions and notes"
}
```

## Common Pitfalls

- **Don't ignore quiet participants** — If someone contributed little, note their input is sparse
- **Don't over-plan** — Keep milestones to 3-5, tasks to 3-7 per milestone
- **Don't assign tasks to people who didn't participate** — Only assign to actual participants
- **Don't lose context in revisions** — The previous plan is always available; build on it
