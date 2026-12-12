from __future__ import annotations

SEED_MEETINGS = [
    {
        "project_id": "PRJ-001",
        "project_name": "Civic Directory Search & Mobile Modernization",
        "client_name": "Civic Directory Partners",
        "transcript_id": "TR-A",
        "meeting_label": "Meeting A — Website Improvements",
        "meeting_date": "2026-11-05",
        "is_followup": False,
        "raw_text": """[00:00] Alex (Consultant): Thanks for joining today, Sarah. Let's walk through what you want to improve on your Brilliant Directories portal.
[00:42] Sarah (Client): Our website search isn't great right now. Visitors complain it takes too long to narrow down local service providers. We definitely need category and sub-category dropdowns plus location distance radius filtering.
[02:15] Alex (Consultant): Got it—category hierarchy and distance radius. Are there other filters or search upgrades you have in mind?
[02:48] Sarah (Client): Yes, we also want 6 custom multi-select attribute facets in the sidebar—like insurance accepted, languages, and weekend availability. And ideally, maybe add AI semantic natural-language search so someone can type a whole sentence.
[04:30] Alex (Consultant): Understood. Anything else on mobile or branding?
[05:05] Sarah (Client): On smartphones, our filter sidebar pushes way down below the results. We want the sidebar filters to collapse cleanly into a mobile drawer on phones under 768px, and keep our sticky header logo visible.
[06:40] Alex (Consultant): What is your target timeline and budget window?
[07:10] Sarah (Client): We'd like to launch Phase 1 by December 15, 2026, and keep custom work focused only on what the core platform can't already do out of the box.""",
    },
    {
        "project_id": "PRJ-002",
        "project_name": "Artisan Marketplace Checkout & Notifications",
        "client_name": "Artisan Marketplace Co.",
        "transcript_id": "TR-B",
        "meeting_label": "Meeting B — E-Commerce Workflow",
        "meeting_date": "2026-11-08",
        "is_followup": False,
        "raw_text": """[00:00] Alex (Consultant): Hi Marcus, let's capture everything needed for your e-commerce checkout and notifications upgrade.
[00:50] Marcus (Client): First, we need live Stripe payment processing for subscriptions and digital product checkouts with HTTPS enforced on our custom domain.
[02:10] Marcus (Client): Second, whenever a customer completes an order, we want automated HTML order confirmation emails sent to the buyer and instant alerts sent to our admin inbox.
[03:35] Alex (Consultant): Are you doing single-vendor payouts or splitting funds across multiple artisans?
[03:55] Marcus (Client): We want automatic multi-vendor split payouts via Stripe Connect so each artisan gets 85% directly. Also, we want real-time SMS order alerts sent to vendors via Twilio.
[05:20] Alex (Consultant): Any ERP or external API dependencies?
[05:45] Marcus (Client): Our finance team wants to verify whether Zapier or webhooks can push order.completed events into our accounting tool, and we need this ready within 5 weeks.""",
    },
    {
        "project_id": "PRJ-001",
        "project_name": "Civic Directory Search & Mobile Modernization",
        "client_name": "Civic Directory Partners",
        "transcript_id": "TR-C",
        "meeting_label": "Meeting C — Follow-up & Scope Changes",
        "meeting_date": "2026-11-19",
        "is_followup": True,
        "raw_text": """[00:00] Alex (Consultant): Welcome back Sarah. We reviewed your approved Meeting A baseline—what changes would you like to discuss today?
[00:45] Sarah (Client): First, to control budget, please remove the 6 custom multi-select attribute facets—we will stick with the built-in 3-tier category dropdowns and location radius filters for now.
[02:10] Sarah (Client): Second, we want to modify the mobile drawer requirement: instead of a standard collapsible drawer, we now want animated bottom-sheet filters with swipeable mobile map cards.
[03:40] Sarah (Client): Third, we want to add a brand-new requirement: let members save their search queries and receive weekly email digest alerts when new matching providers join.
[05:00] Sarah (Client): Also, we need to move our target launch date earlier from December 15 to December 1, 2026. Keep the AI semantic search and mobile sticky header logo as discussed.""",
    },
]
