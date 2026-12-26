# Twiggy Genie â€” System Architecture

## 1. Overview

Twiggy Genie is an AI-powered food ordering assistant built with FastAPI, Google Gemini, PostgreSQL and Model Context Protocol (MCP).

It allows users to discover restaurants, explore menus, manage carts, preview orders, confirm purchases, track orders and request cancellation.

## 2. Architecture Diagram

```mermaid
flowchart TD
    U[User] --> UI[Web Frontend]
    UI --> API[FastAPI Application]
    API --> AUTH[JWT Authentication]
    API --> AGENT[Genie Agent]
    AGENT --> GEMINI[Google Gemini]
    AGENT --> MCP[MCP Server]
    MCP --> TOOLS[Eight MCP Tools]
    API --> SERVICES[Business Services]
    TOOLS --> SERVICES
    SERVICES --> GUARD[Dietary, Allergen and Budget Guardrails]
    SERVICES --> DB[(PostgreSQL - Neon)]
    DB --> DATA[Restaurants, Dishes, Carts and Orders]
