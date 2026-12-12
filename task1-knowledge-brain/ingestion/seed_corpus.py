from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from app.config import settings


@dataclass(frozen=True)
class SeedArticleSpec:
    slug: str
    url: str
    lastmod: str
    title: str
    category: str
    html: str
    screenshot_filename: str | None = None
    screenshot_title: str = ""
    screenshot_lines: tuple[str, ...] = ()


SEED_SPECS: list[SeedArticleSpec] = [
    SeedArticleSpec(
        slug="how-to-upload-website-logo",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000101-how-to-upload-website-logo",
        lastmod="2026-10-12T10:00:00Z",
        title="How to Upload and Resize Your Website Logo",
        category="Design & Branding",
        screenshot_filename="logo_settings.png",
        screenshot_title="Settings > Design Settings > Header Logo",
        screenshot_lines=(
            "Tab: General > Brand Images",
            "Field: Website Logo Upload (Recommended: 260 x 60 px PNG/SVG)",
            "Toggle: Enable Mobile Sticky Header Logo [ON]",
            "Button: Save Changes (Top Right)",
        ),
        html="""
        <html><head><meta name="category" content="Design & Branding"></head><body>
        <nav>Menu Home Support</nav>
        <article>
          <h1>How to Upload and Resize Your Website Logo</h1>
          <p>Update your primary brand logo displayed across the desktop header, mobile navigation bar, and email templates.</p>
          <h2>Step 1: Open Design Settings</h2>
          <ol>
            <li>Log in to the Admin Dashboard and navigate to <strong>Settings &gt; Design Settings</strong>.</li>
            <li>Open the <strong>General</strong> tab and scroll to <strong>Brand Images</strong>.</li>
          </ol>
          <img src="/assets/screenshots/logo_settings.png" alt="Design Settings Brand Images panel showing Website Logo Upload 260x60px and Mobile Sticky Header Logo toggle" />
          <h2>Step 2: Upload and Save</h2>
          <p>Click <strong>Upload Image</strong>, choose a transparent PNG or SVG, adjust the max-height slider if needed, and click <strong>Save Changes</strong>.</p>
          <h2>Troubleshooting Blurry Logos</h2>
          <p>If your logo appears pixelated on Retina screens, upload a 2x asset (520x120px) and keep the display width at 260px.</p>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="stripe-payment-gateway-setup",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000205-stripe-payment-gateway-setup",
        lastmod="2026-11-01T14:20:00Z",
        title="Connecting Stripe Payment Gateway for Member Subscriptions",
        category="Billing & Payments",
        screenshot_filename="stripe_gateway.png",
        screenshot_title="Finance > Payment Settings > Stripe Gateway",
        screenshot_lines=(
            "Gateway Status: Live Mode [Active]",
            "Field: Stripe Publishable Key (pk_live_...)",
            "Field: Stripe Secret Key (sk_live_...)",
            "Webhook Endpoint: /api/webhooks/stripe (invoice.paid, customer.subscription.updated)",
            "Button: Test Connection & Save Gateway",
        ),
        html="""
        <html><head><meta name="category" content="Billing & Payments"></head><body>
        <article>
          <h1>Connecting Stripe Payment Gateway for Member Subscriptions</h1>
          <p>Brilliant Directories supports recurring subscriptions, one-time lead purchases, and digital product checkouts through Stripe.</p>
          <h2>Prerequisites</h2>
          <ul>
            <li>An active Stripe account in good standing with SSL (HTTPS) enabled on your primary domain.</li>
            <li>Admin permissions under <strong>Finance &gt; Payment Settings</strong>.</li>
          </ul>
          <h2>Configure API Keys and Webhooks</h2>
          <p>Enter both your Publishable Key and Secret Key from the Stripe Developers dashboard, then register the webhook endpoint so failed renewals sync automatically.</p>
          <img src="/assets/screenshots/stripe_gateway.png" alt="Stripe Payment Settings showing Live Mode, Publishable Key, Secret Key, and Webhook Endpoint" />
          <h2>Common Payment Gateway Failures</h2>
          <table>
            <thead><tr><th>Error Symptom</th><th>Likely Cause</th><th>Resolution</th></tr></thead>
            <tbody>
              <tr><td>Invalid API Key Provided</td><td>Test key pasted into Live mode</td><td>Verify pk_live_ and sk_live_ keys match Live Mode toggle</td></tr>
              <tr><td>Renewals stay Pending</td><td>Missing Stripe webhook secret</td><td>Add webhook URL /api/webhooks/stripe and copy signing secret</td></tr>
            </tbody>
          </table>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="issue-refunds-and-cancel-subscriptions",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000310-issue-refunds-and-cancel-subscriptions",
        lastmod="2026-10-25T09:15:00Z",
        title="How to Issue Refunds and Cancel Member Subscriptions",
        category="Billing & Payments",
        screenshot_filename="refund_modal.png",
        screenshot_title="Finance > Transaction History > Refund Dialog",
        screenshot_lines=(
            "Action Menu: Actions > Issue Refund",
            "Radio: Full Refund vs Partial Refund Amount",
            "Checkbox: Also Cancel Active Subscription Immediately",
            "Audit Note: Refund Reason (Required for Internal Log)",
        ),
        html="""
        <html><head><meta name="category" content="Billing & Payments"></head><body>
        <article>
          <h1>How to Issue Refunds and Cancel Member Subscriptions</h1>
          <p>Administrators can process full or partial refunds directly from Transaction History when using Stripe or PayPal Express.</p>
          <h2>Process a Refund</h2>
          <ol>
            <li>Go to <strong>Finance &gt; Transaction History</strong> and locate the paid invoice.</li>
            <li>Click <strong>Actions &gt; Issue Refund</strong>, select full or partial amount, and confirm.</li>
          </ol>
          <img src="/assets/screenshots/refund_modal.png" alt="Transaction History Refund Dialog with Full or Partial Refund and Cancel Active Subscription checkbox" />
          <h2>Policy Note on Automated Refunds</h2>
          <p>Refund eligibility, proration, and exception approvals follow your agency's billing policy and always require authorized staff confirmation before funds are returned.</p>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="member-search-and-faceted-filters",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000412-member-search-and-faceted-filters",
        lastmod="2026-11-18T11:30:00Z",
        title="Configuring Directory Search, Category Filters, and Location Radius",
        category="Search & Filtering",
        screenshot_filename="search_filters.png",
        screenshot_title="Toolbox > Sidebar Manager > Member Search Filters",
        screenshot_lines=(
            "Widget: Bootstrap Theme - Search - Member Search Filters",
            "Enabled Built-in Filters: Top Category, Sub Category, Location Radius (km/mi), Keyword",
            "Setting: Instant AJAX Filter Refresh [Enabled]",
            "Limitation: Custom multi-select attribute facets beyond 3 tiers require Custom Widget / Add-on",
        ),
        html="""
        <html><head><meta name="category" content="Search & Filtering"></head><body>
        <article>
          <h1>Configuring Directory Search, Category Filters, and Location Radius</h1>
          <p>Improve how visitors locate members and listings using built-in sidebar search widgets and Google Maps geocoding.</p>
          <h2>Built-in Search Filter Capabilities</h2>
          <ul>
            <li>Keyword search across member company name, bio, and service tags.</li>
            <li>Top-level category, sub-category, and sub-sub-category dropdown filters.</li>
            <li>Distance radius search powered by Google Maps Geocoding API.</li>
          </ul>
          <img src="/assets/screenshots/search_filters.png" alt="Member Search Filters widget settings showing built-in filters and multi-select facet limitation" />
          <h2>Known Limitations &amp; Semantic / AI Search</h2>
          <p>Brilliant Directories provides keyword, category, and geographic radius filtering out of the box. Natural-language AI semantic search, vector ranking, and unlimited dynamic attribute facets are not built into the core search widget and require custom widget or external search API development.</p>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="mobile-responsive-search-and-ux",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000450-mobile-responsive-search-and-ux",
        lastmod="2026-11-20T08:45:00Z",
        title="Optimizing Mobile Search Bar and Responsive Directory Layout",
        category="Search & Filtering",
        screenshot_filename="mobile_search.png",
        screenshot_title="Design Settings > Mobile View & Sticky Search",
        screenshot_lines=(
            "Setting: Mobile Sticky Search Bar [Toggle ON/OFF]",
            "Setting: Collapse Sidebar Filters into Drawer on <768px [ON]",
            "Touch Target Minimum: 44px button height",
        ),
        html="""
        <html><head><meta name="category" content="Search & Filtering"></head><body>
        <article>
          <h1>Optimizing Mobile Search Bar and Responsive Directory Layout</h1>
          <p>Configure how search bars and filter sidebars adapt on smartphones and tablets.</p>
          <h2>Built-in Mobile Settings</h2>
          <p>Under <strong>Settings &gt; Design Settings &gt; Mobile View</strong>, enable the collapsible filter drawer so sidebar filters move above search results on screens narrower than 768px.</p>
          <img src="/assets/screenshots/mobile_search.png" alt="Mobile View settings with Mobile Sticky Search Bar and collapsible filter drawer toggle" />
          <h2>Custom Mobile Layouts</h2>
          <p>Custom bottom-sheet filter animations or swipeable map cards require custom CSS/JS overrides in the Widget Manager.</p>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="ecommerce-checkout-and-order-notifications",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000510-ecommerce-checkout-and-order-notifications",
        lastmod="2026-11-10T16:00:00Z",
        title="E-Commerce Checkout Flow, Order Notifications, and Digital Products",
        category="E-Commerce & Orders",
        screenshot_filename="checkout_notifications.png",
        screenshot_title="Emails > Email Templates > Order & Checkout Triggers",
        screenshot_lines=(
            "Built-in Trigger: order-confirmation-member (HTML Template)",
            "Built-in Trigger: new-order-admin-alert (Instant Email)",
            "Checkout Mode: Single-page Stripe/PayPal Checkout",
            "Limitation: Multi-vendor split payouts and SMS notifications require custom webhook/Twilio integration",
        ),
        html="""
        <html><head><meta name="category" content="E-Commerce & Orders"></head><body>
        <article>
          <h1>E-Commerce Checkout Flow, Order Notifications, and Digital Products</h1>
          <p>Configure checkout pages and automated transactional email notifications when a customer completes an order.</p>
          <h2>Built-in Order Email Templates</h2>
          <p>Navigate to <strong>Emails &gt; Email Templates</strong> and edit <code>order-confirmation-member</code> and <code>new-order-admin-alert</code>.</p>
          <img src="/assets/screenshots/checkout_notifications.png" alt="Email Templates screen showing order-confirmation-member and multi-vendor split limitation" />
          <h2>Checkout Customization Limitations</h2>
          <p>Core checkout supports single-vendor payments via Stripe or PayPal. Custom multi-step B2B purchase-order workflows, ERP sync, or SMS order alerts via Twilio require custom development using webhooks.</p>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="email-deliverability-smtp-spf-dkim",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000602-email-deliverability-smtp-spf-dkim",
        lastmod="2026-09-28T12:00:00Z",
        title="Troubleshooting Email Deliverability: SMTP, SPF, and DKIM Records",
        category="Email & Notifications",
        html="""
        <html><head><meta name="category" content="Email & Notifications"></head><body>
        <article>
          <h1>Troubleshooting Email Deliverability: SMTP, SPF, and DKIM Records</h1>
          <p>If welcome emails or password resets land in spam, verify your DNS SPF and DKIM TXT records under <strong>Emails &gt; Email Deliverability</strong>.</p>
          <h2>Checklist</h2>
          <ol>
            <li>Ensure your From Address matches your verified primary domain.</li>
            <li>Add the recommended SPF include record and CNAME DKIM keys at your DNS registrar.</li>
            <li>Send a test message via <strong>Emails &gt; Send Test Email</strong> and inspect SMTP response logs.</li>
          </ol>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="custom-domain-ssl-https-setup",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000645-custom-domain-ssl-https-setup",
        lastmod="2026-09-14T15:10:00Z",
        title="Connecting a Custom Domain and Enabling Free SSL (HTTPS)",
        category="Domains & Security",
        html="""
        <html><head><meta name="category" content="Domains & Security"></head><body>
        <article>
          <h1>Connecting a Custom Domain and Enabling Free SSL (HTTPS)</h1>
          <p>Point your A record to the platform IPv4 address and enable Let's Encrypt SSL in <strong>Settings &gt; Domain Manager</strong>.</p>
          <h2>Force HTTPS Redirects</h2>
          <p>After SSL status displays <strong>Active</strong>, toggle <strong>Force HTTPS on All Pages</strong> to prevent mixed-content warnings during Stripe checkout.</p>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="membership-plans-and-feature-permissions",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000701-membership-plans-and-feature-permissions",
        lastmod="2026-10-05T10:20:00Z",
        title="Managing Membership Plans, Pricing Tiers, and Post Permissions",
        category="Membership Management",
        html="""
        <html><head><meta name="category" content="Membership Management"></head><body>
        <article>
          <h1>Managing Membership Plans, Pricing Tiers, and Post Permissions</h1>
          <p>Control which post types (coupons, events, jobs, classifieds, photo albums) each membership tier can publish and whether listings require admin approval.</p>
          <h2>Key Settings</h2>
          <ul>
            <li>Navigate to <strong>Finance &gt; Membership Plans</strong> and edit any tier.</li>
            <li>Set monthly, quarterly, or annual billing cycles and optional free trial days.</li>
            <li>Use the <strong>Post Publishing</strong> tab to cap max listings per tier.</li>
          </ul>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="custom-widgets-and-css-overrides",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000780-custom-widgets-and-css-overrides",
        lastmod="2026-11-04T13:00:00Z",
        title="Creating Custom Widgets and Safe CSS Overrides After Updates",
        category="Developer & Customization",
        html="""
        <html><head><meta name="category" content="Developer & Customization"></head><body>
        <article>
          <h1>Creating Custom Widgets and Safe CSS Overrides After Updates</h1>
          <p>When customizing page templates, clone the default widget in <strong>Toolbox &gt; Widget Manager</strong> rather than editing core files directly.</p>
          <h2>Fixing Layout Issues After Platform Updates</h2>
          <p>If a platform update changes CSS class behavior on custom widgets, clear the website cache under <strong>Dashboard &gt; Refresh Cache</strong> and compare your cloned widget against the default template.</p>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="webhooks-and-zapier-api-integrations",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000830-webhooks-and-zapier-api-integrations",
        lastmod="2026-11-15T17:40:00Z",
        title="Using Webhooks, REST API Keys, and Zapier Automations",
        category="Developer & Customization",
        html="""
        <html><head><meta name="category" content="Developer & Customization"></head><body>
        <article>
          <h1>Using Webhooks, REST API Keys, and Zapier Automations</h1>
          <p>Trigger external automations whenever a member signs up, updates a profile, submits a lead, or completes an order.</p>
          <h2>Supported Webhook Events</h2>
          <ul>
            <li><code>member.created</code>, <code>member.updated</code>, <code>lead.submitted</code>, <code>order.completed</code></li>
            <li>Generate API tokens under <strong>Developer Hub &gt; API Keys</strong> with scoped read/write permissions.</li>
          </ul>
        </article>
        </body></html>
        """,
    ),
    SeedArticleSpec(
        slug="seo-sitemap-and-canonical-urls",
        url="https://support.brilliantdirectories.com/support/solutions/articles/1200000890-seo-sitemap-and-canonical-urls",
        lastmod="2026-10-19T09:00:00Z",
        title="Managing XML Sitemaps, Meta Tags, and Canonical URLs for SEO",
        category="SEO & Growth",
        html="""
        <html><head><meta name="category" content="SEO & Growth"></head><body>
        <article>
          <h1>Managing XML Sitemaps, Meta Tags, and Canonical URLs for SEO</h1>
          <p>Brilliant Directories automatically generates an XML sitemap at <code>/sitemap.xml</code> and updates it daily when new member profiles or posts are published.</p>
          <h2>SEO Templates</h2>
          <p>Customize dynamic title and meta description variables under <strong>My Content &gt; SEO Templates</strong>.</p>
        </article>
        </body></html>
        """,
    ),
]


def _render_screenshot(path: Path, title: str, lines: tuple[str, ...]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    width, height = 920, 420
    img = Image.new("RGB", (width, height), color=(248, 250, 252))
    draw = ImageDraw.Draw(img)

    # Window chrome bar
    draw.rectangle([(0, 0), (width, 54)], fill=(15, 23, 42))
    draw.ellipse([(18, 20), (30, 32)], fill=(239, 68, 68))
    draw.ellipse([(38, 20), (50, 32)], fill=(245, 158, 11))
    draw.ellipse([(58, 20), (70, 32)], fill=(34, 197, 94))

    try:
        title_font = ImageFont.truetype("arial.ttf", 19)
        body_font = ImageFont.truetype("arial.ttf", 16)
    except OSError:
        title_font = ImageFont.load_default()
        body_font = ImageFont.load_default()

    draw.text((92, 16), title, fill=(248, 250, 252), font=title_font)

    # Panel card
    draw.rounded_rectangle([(24, 78), (width - 24, height - 24)], radius=12, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
    y = 104
    for idx, line in enumerate(lines):
        box_fill = (238, 242, 255) if idx == 0 else (248, 250, 252)
        draw.rounded_rectangle([(46, y), (width - 46, y + 48)], radius=8, fill=box_fill, outline=(226, 232, 240), width=1)
        text_color = (55, 48, 163) if idx == 0 else (30, 41, 59)
        draw.text((64, y + 14), line, fill=text_color, font=body_font)
        y += 64

    img.save(path, format="PNG")


def ensure_seed_assets() -> Path:
    base = Path(settings.seed_assets_dir)
    screenshots_dir = base / "screenshots"
    try:
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        for spec in SEED_SPECS:
            if spec.screenshot_filename:
                out = screenshots_dir / spec.screenshot_filename
                if not out.exists():
                    _render_screenshot(out, spec.screenshot_title, spec.screenshot_lines)
    except OSError:
        pass
    return base
