"""Tests for planning.output.PlanFormatter."""

import pytest
from planning.output import PlanFormatter


SAMPLE_PLAN = {
    "title": "Build REST API",
    "summary": "A plan to build a REST API with auth and database.",
    "milestones": [
        {
            "title": "Setup",
            "description": "Project scaffolding",
            "tasks": [
                {
                    "title": "Initialize repo",
                    "description": "Create project structure",
                    "assignee": "Alice",
                    "priority": "high",
                    "dependencies": [],
                },
                {
                    "title": "Configure database",
                    "description": "Set up PostgreSQL",
                    "assignee": "Bob",
                    "priority": "high",
                    "dependencies": ["Initialize repo"],
                },
            ],
        },
        {
            "title": "API Development",
            "description": "Core API endpoints",
            "tasks": [
                {
                    "title": "Implement auth",
                    "description": "JWT-based authentication",
                    "assignee": "Alice",
                    "priority": "critical",
                    "dependencies": ["Configure database"],
                },
            ],
        },
    ],
    "risks": [
        {
            "description": "Database migration issues",
            "impact": "medium",
            "mitigation": "Use Alembic for versioned migrations",
        },
    ],
    "user_plans": [
        {
            "user_name": "Alice",
            "user_id": "u1",
            "tasks": [
                {"title": "Initialize repo", "priority": "high"},
                {"title": "Implement auth", "priority": "critical"},
            ],
            "summary": "You're handling project setup and authentication.",
        },
        {
            "user_name": "Bob",
            "user_id": "u2",
            "tasks": [
                {"title": "Configure database", "priority": "high"},
            ],
            "summary": "You're responsible for database configuration.",
        },
    ],
    "notes": "Assuming Python 3.11+ with FastAPI.",
}


class TestFormatFullPlan:
    def test_returns_messages(self):
        messages = PlanFormatter.format_full_plan(SAMPLE_PLAN)
        assert isinstance(messages, list)
        assert len(messages) >= 1

    def test_contains_title(self):
        messages = PlanFormatter.format_full_plan(SAMPLE_PLAN)
        full_text = "\n".join(messages)
        assert "Build REST API" in full_text

    def test_contains_milestones(self):
        full_text = "\n".join(PlanFormatter.format_full_plan(SAMPLE_PLAN))
        assert "Setup" in full_text
        assert "API Development" in full_text

    def test_contains_tasks(self):
        full_text = "\n".join(PlanFormatter.format_full_plan(SAMPLE_PLAN))
        assert "Initialize repo" in full_text
        assert "@Alice" in full_text

    def test_contains_risks(self):
        full_text = "\n".join(PlanFormatter.format_full_plan(SAMPLE_PLAN))
        assert "Database migration" in full_text


class TestFormatUserSummary:
    def test_format(self):
        user_plan = SAMPLE_PLAN["user_plans"][0]
        text = PlanFormatter.format_user_summary(user_plan)
        assert "Initialize repo" in text
        assert "Implement auth" in text

    def test_empty_tasks(self):
        text = PlanFormatter.format_user_summary({
            "user_name": "Charlie",
            "tasks": [],
            "summary": "No tasks assigned.",
        })
        assert "No tasks assigned" in text


class TestFormatStatus:
    def test_format(self):
        state_dict = {
            "title": "Build API",
            "phase": "collecting",
            "participants": [
                {"user_name": "Alice"},
                {"user_name": "Bob"},
            ],
            "inputs": [{"content": "x"}, {"content": "y"}],
            "revision_count": 0,
        }
        text = PlanFormatter.format_status(state_dict)
        assert "Build API" in text
        assert "collecting" in text
        assert "Alice" in text
        assert "2" in text  # 2 inputs


class TestSplitMessages:
    def test_short_text_no_split(self):
        result = PlanFormatter._split_messages("short text")
        assert result == ["short text"]

    def test_long_text_splits(self):
        long_text = "\n".join(["line " * 50] * 50)
        result = PlanFormatter._split_messages(long_text)
        assert len(result) > 1
        for chunk in result:
            assert len(chunk) <= PlanFormatter.MAX_MESSAGE_LENGTH
