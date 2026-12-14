# ProyectoCatalogo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `ProyectoCatalogo/`, a fast, white-label editorial product catalog template for retail, wholesale, and hybrid businesses with an integrated mobile/PC `/admin` panel, color/stock management, minimum quantity rules, and validated WhatsApp order & support checkout.

**Architecture:** Unified Next.js (App Router, TypeScript) monolith backed by Drizzle ORM + `@libsql/client` (local SQLite file `./data/local.db` by default, zero-config switchable to Turso in cloud) and a hybrid WebP image storage adapter (`public/uploads/` locally or Cloudinary CDN). Commercial pricing/minimums and WhatsApp message formatting live in pure tested TypeScript modules; UI follows `motionsites-web-builder` (`vell-lookbook` + `craft.md`), `hallmark`, and `anti-ai-design` over locked semantic CSS tokens (`src/styles/tokens.css`).

**Tech Stack:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4 / PostCSS + semantic `tokens.css`, Drizzle ORM, `@libsql/client`, `motion` (`motion/react`), `zod`, `sharp`, Vitest, Testing Library, Playwright (`shoot.py` visual QA).

**Spec:** `docs/superpowers/specs/2026-12-14-proyecto-catalogo-design.md`

## Global Constraints

- Target folder: `c:\Users\JESUS\Desktop\Antigravity\ProyectoCatalogo`
- **Zero AI Slop Palette:** Strictly ban purple/indigo/violet accents, SaaS dark-slate/pure-black backgrounds (`#0f172a`, `#111827`, `#000000`), neon glows, blurry floating card drop-shadows, and neon-green pulsing WhatsApp blobs.
- **Locked Editorial Tokens (`src/styles/tokens.css`):** Warm cotton paper `--bg-paper: #F7F5F0`, secondary surface `--bg-surface: #EFECE4`, elevated surface `--bg-elevated: #FAF9F6`, warm mineral charcoal `--ink-primary: #181715`, `1px` architectural hairline borders `rgba(24, 23, 21, 0.12)`, and 4 curated accents (`terracotta: #9E472A`, `olive: #3B523E`, `ochre: #8A5A1E`, `mineral: #35434A`).
- **Typography Purity (Hallmark Gate 38a):** Display headings must always be upright roman (`font-style: normal` — never italic emphasis words inside headings). All prices, minimums, SKUs, and cart totals must use `--font-mono` with `font-variant-numeric: tabular-nums`.
- **Mobile & Motion Discipline:** Root `html, body` sets `background: var(--bg-paper); overflow-x: clip;` as the first CSS rule; zero horizontal scroll across `320px`, `375px`, `414px`, and `768px`; entrance/drawer easing `cubic-bezier(0.22, 1, 0.36, 1)` with mandatory `@media (prefers-reduced-motion: reduce)` fallback.
- **Strict TDD:** Every task writes failing tests first, verifies failure, implements minimal passing code, verifies pass, and commits cleanly.

---

## File Map

- `ProyectoCatalogo/package.json` — Scripts (`dev`, `build`, `start`, `test`, `db:seed`) and dependencies.
- `ProyectoCatalogo/tsconfig.json`, `next.config.ts`, `vitest.config.ts`, `.env.example`, `.gitignore` — Project configuration.
- `ProyectoCatalogo/src/db/schema.ts` — Drizzle SQLite tables (`storeConfig`, `categories`, `products`, `productImages`, `productColors`) and TypeScript inferred types.
- `ProyectoCatalogo/src/db/index.ts` — Dual LibSQL client factory (`createDbClient` for `:memory:` tests, `file:./data/local.db` local, or `TURSO_DATABASE_URL` cloud) + schema bootstrap helper (`ensureSchema`).
- `ProyectoCatalogo/src/db/queries.ts` — Typed repository functions for storefront reads, product/color quick stock toggles, full CRUD, and `store_config` updates.
- `ProyectoCatalogo/src/db/seed.ts` — Realistic editorial showroom seed data (store config, 4 categories, 8 multi-color wholesale/retail products with SVG/WebP studio product artwork).
- `ProyectoCatalogo/src/lib/pricing/engine.ts` — Pure commercial rules engine (`isProductEffectivelyOutOfStock`, `evaluateCart`) supporting `retail`, `wholesale`, and `hybrid` modes + assorted color minimums.
- `ProyectoCatalogo/src/lib/whatsapp/message.ts` — Pure WhatsApp order & contextual support message formatter and `https://wa.me/` URL builder.
- `ProyectoCatalogo/src/lib/auth/session.ts` — HMAC-SHA256 stateless admin session token signer/verifier and cookie helper.
- `ProyectoCatalogo/src/lib/validation/schemas.ts` — Zod validation schemas for products, colors, categories, store settings, and cart validation requests.
- `ProyectoCatalogo/src/lib/storage/adapter.ts` — Hybrid image processor (`sharp` WebP compression max 1400px q82 -> local `public/uploads/` or Cloudinary REST upload).
- `ProyectoCatalogo/src/app/api/auth/login/route.ts` & `logout/route.ts` — Admin login/logout endpoints.
- `ProyectoCatalogo/src/app/api/cart/validate/route.ts` — Pre-WhatsApp live stock/price/minimum cart revalidation endpoint.
- `ProyectoCatalogo/src/app/api/admin/products/route.ts`, `[id]/route.ts`, `[id]/quick/route.ts` — Admin product CRUD & 1-tap quick toggle endpoints.
- `ProyectoCatalogo/src/app/api/admin/categories/route.ts`, `[id]/route.ts` — Admin category CRUD endpoints.
- `ProyectoCatalogo/src/app/api/admin/settings/route.ts` — White-label `store_config` endpoint.
- `ProyectoCatalogo/src/app/api/admin/upload/route.ts` — Multi-image mobile/PC upload endpoint.
- `ProyectoCatalogo/src/styles/tokens.css` & `ProyectoCatalogo/src/app/globals.css` — Locked design tokens, grain layer, and utility bindings.
- `ProyectoCatalogo/src/app/layout.tsx` — Fonts (`Cormorant_Garamond` upright / `Plus_Jakarta_Sans` / `JetBrains_Mono`), dynamic `data-accent` attribute, OpenGraph base metadata.
- `ProyectoCatalogo/src/components/store/CatalogExperience.tsx` — Client shell orchestrating instant search, category strip, asymmetric `1px` hairline grid, product drawer, smart cart drawer, and policies/support bar.
- `ProyectoCatalogo/src/components/store/ProductCell.tsx` — Editorial product cell with index number (`01 / 08`), dual retail/wholesale pricing, `MÍN. X UDS` tag, `AGOTADO` stamp, and color swatches with diagonal hairline strike when out of stock.
- `ProyectoCatalogo/src/components/store/ProductDrawer.tsx` — Tactile slide-over detail sheet with image gallery, color selector, minimum-aware quantity stepper, and contextual WhatsApp product inquiry link.
- `ProyectoCatalogo/src/components/store/CartDrawer.tsx` — Smart cart with wholesale progress bar, live `/api/cart/validate` check, optional buyer name/city inputs, and 1-tap WhatsApp order dispatch.
- `ProyectoCatalogo/src/components/store/PoliciesSheet.tsx` — Commercial minimum rules & support drawer.
- `ProyectoCatalogo/src/app/(store)/page.tsx` & `ProyectoCatalogo/src/app/(store)/p/[slug]/page.tsx` — SSR storefront & shareable product route with dynamic WhatsApp OpenGraph preview tags.
- `ProyectoCatalogo/src/app/admin/login/page.tsx`, `ProyectoCatalogo/src/app/admin/page.tsx`, `ProyectoCatalogo/src/app/admin/products/new/page.tsx`, `ProyectoCatalogo/src/app/admin/products/[id]/page.tsx`, `ProyectoCatalogo/src/app/admin/categories/page.tsx`, `ProyectoCatalogo/src/app/admin/settings/page.tsx` — Mobile-first integrated admin panel.
- `ProyectoCatalogo/src/components/admin/AdminInventoryClient.tsx`, `ProductForm.tsx`, `CategoriesClient.tsx`, `SettingsForm.tsx`, `AdminNav.tsx` — Interactive admin components.

---

### Task 1: Project Scaffolding, Drizzle SQLite Schema, Repository Queries & Seed

**Files:**
- Create: `ProyectoCatalogo/package.json`
- Create: `ProyectoCatalogo/tsconfig.json`
- Create: `ProyectoCatalogo/next.config.ts`
- Create: `ProyectoCatalogo/postcss.config.mjs`
- Create: `ProyectoCatalogo/vitest.config.ts`
- Create: `ProyectoCatalogo/.env.example`
- Create: `ProyectoCatalogo/.gitignore`
- Create: `ProyectoCatalogo/src/db/schema.ts`
- Create: `ProyectoCatalogo/src/db/index.ts`
- Create: `ProyectoCatalogo/src/db/queries.ts`
- Create: `ProyectoCatalogo/src/db/seed.ts`
- Test: `ProyectoCatalogo/tests/db.test.ts`

**Interfaces:**
- Produces:
  - `SaleMode = 'retail' | 'wholesale' | 'hybrid'`
  - `AccentTheme = 'terracotta' | 'olive' | 'ochre' | 'mineral'`
  - `ProductStatus = 'active' | 'out_of_stock' | 'hidden'`
  - `ColorStatus = 'available' | 'out_of_stock'`
  - `CatalogProduct` (product with `images: ProductImageRow[]`, `colors: ProductColorRow[]`, `categoryName: string | null`)
  - `createTestDb()` / `getDb()` / `ensureSchema(db)` / `seedDatabase(db)`
  - Repository functions in `src/db/queries.ts`: `getStoreConfig(db)`, `updateStoreConfig(db, input)`, `listCategories(db, opts?)`, `upsertCategory(db, input)`, `deleteCategory(db, id)`, `listCatalogProducts(db, opts?)`, `getProductBySlug(db, slug)`, `getProductById(db, id)`, `saveProduct(db, input)`, `quickUpdateProduct(db, id, patch)`, `toggleColorStock(db, colorId)`, `deleteProduct(db, id)`.

- [ ] **Step 1: Initialize `ProyectoCatalogo` configuration files and install dependencies**

Create `ProyectoCatalogo/package.json`:
```json
{
  "name": "proyecto-catalogo",
  "version": "1.0.0",
  "private": true,
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start",
    "test": "vitest run",
    "test:watch": "vitest",
    "db:seed": "tsx src/db/seed.ts"
  },
  "dependencies": {
    "@libsql/client": "^0.14.0",
    "drizzle-orm": "^0.38.4",
    "lucide-react": "^0.475.0",
    "motion": "^12.4.7",
    "next": "^15.2.0",
    "react": "^19.0.0",
    "react-dom": "^19.0.0",
    "sharp": "^0.33.5",
    "zod": "^3.24.2"
  },
  "devDependencies": {
    "@testing-library/jest-dom": "^6.6.3",
    "@testing-library/react": "^16.2.0",
    "@types/node": "^22.13.4",
    "@types/react": "^19.0.10",
    "@types/react-dom": "^19.0.4",
    "@vitejs/plugin-react": "^4.3.4",
    "jsdom": "^26.0.0",
    "postcss": "^8.5.3",
    "tailwindcss": "^4.0.8",
    "@tailwindcss/postcss": "^4.0.8",
    "tsx": "^4.19.3",
    "typescript": "^5.7.3",
    "vitest": "^3.0.6"
  }
}
```

Create `ProyectoCatalogo/tsconfig.json`, `next.config.ts`, `postcss.config.mjs`, `vitest.config.ts` (with `@/*` -> `./src/*` alias), `.env.example`, and `.gitignore`, then run `npm install` inside `ProyectoCatalogo`.

- [ ] **Step 2: Write the failing database & repository test (`ProyectoCatalogo/tests/db.test.ts`)**

```typescript
import { describe, it, expect, beforeEach } from 'vitest';
import { createDbFromUrl, ensureSchema, type AppDb } from '@/db';
import { seedDatabase } from '@/db/seed';
import {
  getStoreConfig,
  updateStoreConfig,
  listCatalogProducts,
  getProductBySlug,
  quickUpdateProduct,
  toggleColorStock,
  saveProduct,
} from '@/db/queries';

describe('Database schema, seed & queries', () => {
  let db: AppDb;

  beforeEach(async () => {
    db = createDbFromUrl(':memory:');
    await ensureSchema(db);
    await seedDatabase(db);
  });

  it('returns seeded store_config and updates white-label settings', async () => {
    const config = await getStoreConfig(db);
    expect(config.id).toBe(1);
    expect(config.saleMode).toBe('hybrid');
    expect(config.wholesaleMinTotalUnits).toBeGreaterThanOrEqual(1);

    const updated = await updateStoreConfig(db, {
      ...config,
      storeName: 'Casa Textil Mayorista',
      saleMode: 'wholesale',
      accentTheme: 'olive',
    });
    expect(updated.storeName).toBe('Casa Textil Mayorista');
    expect(updated.saleMode).toBe('wholesale');
    expect(updated.accentTheme).toBe('olive');
  });

  it('lists visible catalog products with sorted images and colors', async () => {
    const products = await listCatalogProducts(db, { includeHidden: false });
    expect(products.length).toBeGreaterThanOrEqual(6);
    expect(products[0].images.length).toBeGreaterThanOrEqual(1);
  });

  it('toggles individual color availability and quick-updates product stock/prices', async () => {
    const products = await listCatalogProducts(db, { includeHidden: true });
    const withColors = products.find((p) => p.colors.length >= 2)!;
    const targetColor = withColors.colors[0];

    const toggled = await toggleColorStock(db, targetColor.id);
    expect(toggled.status).toBe(
      targetColor.status === 'available' ? 'out_of_stock' : 'available'
    );

    const patched = await quickUpdateProduct(db, withColors.id, {
      status: 'out_of_stock',
      retailPrice: 99000,
    });
    expect(patched?.status).toBe('out_of_stock');
    expect(patched?.retailPrice).toBe(99000);
  });

  it('creates and updates a product with images and colors cleanly', async () => {
    const created = await saveProduct(db, {
      categoryId: 1,
      name: 'Vasija Gres Artesanal',
      sku: 'VG-10',
      description: 'Torneada a mano en gres mineral.',
      retailPrice: 68000,
      wholesalePrice: 49000,
      minQuantity: 3,
      isFeatured: true,
      status: 'active',
      images: [{ url: '/uploads/vasija.webp', altText: 'Vasija Gres', sortOrder: 0 }],
      colors: [
        { name: 'Arcilla', hexCode: '#9E472A', status: 'available', sortOrder: 0 },
        { name: 'Arena', hexCode: '#D8CFC2', status: 'out_of_stock', sortOrder: 1 },
      ],
    });

    const fetched = await getProductBySlug(db, created.slug);
    expect(fetched?.name).toBe('Vasija Gres Artesanal');
    expect(fetched?.minQuantity).toBe(3);
    expect(fetched?.colors).toHaveLength(2);
    expect(fetched?.colors[1].status).toBe('out_of_stock');
  });
});
```

- [ ] **Step 3: Run test to verify it fails**

Run (inside `ProyectoCatalogo`): `npx vitest run tests/db.test.ts`
Expected: FAIL (`Cannot find module '@/db'`)

- [ ] **Step 4: Implement `src/db/schema.ts`, `src/db/index.ts`, `src/db/queries.ts`, and `src/db/seed.ts`**

Implement the 5 SQLite tables (`store_config`, `categories`, `products`, `product_images`, `product_colors`) in `src/db/schema.ts`, idempotent SQL `CREATE TABLE IF NOT EXISTS` in `ensureSchema(db)` so any fresh clone or `:memory:` test boots immediately without manual CLI ceremony, slug uniqueness handling in `saveProduct`, and 8 realistic showroom products across 4 categories in `src/db/seed.ts` (plus crisp self-contained studio SVG product illustrations in `public/seed/` so the template renders real, warm editorial visuals out of the box without broken links).

- [ ] **Step 5: Run test to verify it passes**

Run (inside `ProyectoCatalogo`): `npx vitest run tests/db.test.ts`
Expected: PASS (4 passed)

---

### Task 2: Commercial Pricing Engine & WhatsApp Message Builder

**Files:**
- Create: `ProyectoCatalogo/src/lib/pricing/engine.ts`
- Create: `ProyectoCatalogo/src/lib/whatsapp/message.ts`
- Test: `ProyectoCatalogo/tests/pricing.test.ts`
- Test: `ProyectoCatalogo/tests/whatsapp.test.ts`

**Interfaces:**
- Consumes: `CatalogProduct`, `StoreConfigRow`, `SaleMode` from `@/db/schema` & `@/db/queries`.
- Produces:
  - `isProductEffectivelyOutOfStock(product: Pick<CatalogProduct, 'status' | 'colors'>): boolean`
  - `CartInputItem = { productId: number; colorId: number | null; quantity: number }`
  - `EvaluatedCartLine = { key: string; productId: number; slug: string; name: string; sku: string | null; imageUrl: string | null; colorId: number | null; colorName: string | null; colorHex: string | null; quantity: number; minQuantity: number; retailUnitPrice: number; wholesaleUnitPrice: number | null; appliedUnitPrice: number; lineTotal: number; meetsProductMinimum: boolean; productTotalUnits: number; availabilityIssue: string | null }`
  - `CartEvaluation = { lines: EvaluatedCartLine[]; totalUnits: number; retailSubtotal: number; appliedSubtotal: number; totalSavings: number; appliedTier: 'retail' | 'wholesale'; canCheckout: boolean; blockingReasons: string[]; wholesaleProgress: { unlocked: boolean; unitsRemaining: number; amountRemaining: number; progressRatio: number; message: string } }`
  - `evaluateCart(items: CartInputItem[], productsMap: Map<number, CatalogProduct>, config: StoreConfigRow): CartEvaluation`
  - `buildWhatsAppOrderMessage(evalResult: CartEvaluation, config: StoreConfigRow, customer?: { name?: string; city?: string; notes?: string }): string`
  - `buildWhatsAppOrderUrl(evalResult: CartEvaluation, config: StoreConfigRow, customer?: { name?: string; city?: string; notes?: string }): string`
  - `buildWhatsAppSupportUrl(config: StoreConfigRow, productContext?: { name: string; sku?: string | null; url?: string }): string`

- [ ] **Step 1: Write failing tests in `tests/pricing.test.ts` and `tests/whatsapp.test.ts`**

Cover all business rules from Spec §4:
1. Product is effectively out of stock if `status === 'out_of_stock'` OR all its defined colors are `'out_of_stock'`.
2. Assorted colors of the same product sum together toward `product.minQuantity` (e.g., `minQuantity = 4`: 2 Arena + 2 Oliva passes!).
3. `retail` mode always applies `retailPrice` and unlocks checkout once per-product minimums pass.
4. `wholesale` mode applies `wholesalePrice ?? retailPrice` and blocks checkout until global `wholesaleMinTotalUnits` and `wholesaleMinTotalAmount` are met.
5. `hybrid` mode allows checkout at `retailPrice` below threshold (with exact `unitsRemaining` progress bar) and automatically switches all eligible lines to `wholesalePrice` + calculates `totalSavings` once global threshold is reached.
6. Out-of-stock color or missing required color flags `availabilityIssue` and sets `canCheckout: false`.
7. `buildWhatsAppOrderMessage` and `buildWhatsAppSupportUrl` format tabular numbers cleanly, sanitize phone digits, and URI-encode accented Spanish characters accurately.

- [ ] **Step 2: Run tests to verify they fail**

Run: `npx vitest run tests/pricing.test.ts tests/whatsapp.test.ts`
Expected: FAIL (`Cannot find module '@/lib/pricing/engine'`)

- [ ] **Step 3: Implement `src/lib/pricing/engine.ts` and `src/lib/whatsapp/message.ts`**

Implement pure deterministic functions with locale currency helper (`formatMoney(amount, symbol, locale)`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `npx vitest run tests/pricing.test.ts tests/whatsapp.test.ts`
Expected: PASS

---

### Task 3: Admin Auth, Zod Schemas, Hybrid Image Storage & Backend API Routes

**Files:**
- Create: `ProyectoCatalogo/src/lib/auth/session.ts`
- Create: `ProyectoCatalogo/src/lib/validation/schemas.ts`
- Create: `ProyectoCatalogo/src/lib/storage/adapter.ts`
- Create: `ProyectoCatalogo/src/app/api/auth/login/route.ts`
- Create: `ProyectoCatalogo/src/app/api/auth/logout/route.ts`
- Create: `ProyectoCatalogo/src/app/api/cart/validate/route.ts`
- Create: `ProyectoCatalogo/src/app/api/admin/products/route.ts`
- Create: `ProyectoCatalogo/src/app/api/admin/products/[id]/route.ts`
- Create: `ProyectoCatalogo/src/app/api/admin/products/[id]/quick/route.ts`
- Create: `ProyectoCatalogo/src/app/api/admin/categories/route.ts`
- Create: `ProyectoCatalogo/src/app/api/admin/categories/[id]/route.ts`
- Create: `ProyectoCatalogo/src/app/api/admin/settings/route.ts`
- Create: `ProyectoCatalogo/src/app/api/admin/upload/route.ts`
- Test: `ProyectoCatalogo/tests/auth-and-api.test.ts`

**Interfaces:**
- Consumes: `@/db/queries`, `@/lib/pricing/engine`.
- Produces:
  - `createAdminSessionToken(secret: string, ttlSeconds?: number): string`
  - `verifyAdminSessionToken(token: string | undefined, secret: string): boolean`
  - `requireAdminRequest(req: Request): Response | null`
  - `storeUploadedImage(buffer: Buffer, filename: string): Promise<{ url: string; width: number; height: number }>`
  - Validated JSON endpoints for login, cart live validation, admin CRUD, 1-tap quick toggles, and WebP image upload.

- [ ] **Step 1: Write failing tests in `tests/auth-and-api.test.ts`**

Test:
1. HMAC session signing, expiration rejection, and tampering rejection (`verifyAdminSessionToken`).
2. `productInputSchema` & `storeConfigInputSchema` rejecting negative prices, `minQuantity < 1`, invalid hex codes, and non-numeric WhatsApp phones.
3. Local WebP image compression via `sharp` producing a valid `.webp` file <= 1400px wide.
4. `POST /api/cart/validate` catching a color that just turned `out_of_stock` in the DB and returning `canCheckout: false` with the updated live product state.
5. `PATCH /api/admin/products/[id]/quick` rejecting unauthenticated calls (`401`) and toggling product/color stock when authenticated (`200`).

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run tests/auth-and-api.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement auth, validation, storage adapter, and API route handlers**

Use `crypto.timingSafeEqual` for password & HMAC verification, `sharp` for automatic WebP compression (`resize({ width: 1400, withoutEnlargement: true }).webp({ quality: 82 })`), Cloudinary fallback when `process.env.CLOUDINARY_URL` is present, and clean Next.js App Router `NextResponse.json` handlers.

- [ ] **Step 4: Run test to verify it passes**

Run: `npx vitest run tests/auth-and-api.test.ts`
Expected: PASS

---

### Task 4: Editorial Design System (`tokens.css`), Typography & Anti-AI Slop Guardrails

**Files:**
- Create: `ProyectoCatalogo/src/styles/tokens.css`
- Create: `ProyectoCatalogo/src/app/globals.css`
- Create: `ProyectoCatalogo/src/app/layout.tsx`
- Create: `ProyectoCatalogo/src/components/ui/GrainOverlay.tsx`
- Create: `ProyectoCatalogo/src/components/ui/ColorSwatch.tsx`
- Create: `ProyectoCatalogo/src/components/ui/StatusStamp.tsx`
- Test: `ProyectoCatalogo/tests/design-tokens.test.ts`

**Interfaces:**
- Produces:
  - Locked semantic CSS custom properties (`--bg-paper`, `--bg-surface`, `--bg-elevated`, `--ink-primary`, `--ink-secondary`, `--ink-muted`, `--border-hairline`, `--border-strong`, `--accent`, `--accent-soft`, `--accent-ink`, `--ease-editorial`).
  - Curated `[data-accent="terracotta" | "olive" | "ochre" | "mineral"]` theme scopes.
  - Reusable `ColorSwatch` (with diagonal hairline strike & `aria-disabled` when `out_of_stock` and all interactive focus/hover/active states) and `StatusStamp` (`AGOTADO`, `MÍN. X UDS`, `MAYORISTA`).

- [ ] **Step 1: Write failing design-system & anti-slop audit test (`tests/design-tokens.test.ts`)**

Test that:
1. `src/styles/tokens.css` sets `html, body` background as its first rule and includes `overflow-x: clip` and `@media (prefers-reduced-motion: reduce)`.
2. `src/styles/tokens.css` defines all 4 curated organic accents (`terracotta`, `olive`, `ochre`, `mineral`) and contains **zero** banned AI-slop hexes/tokens (`#0f172a`, `#111827`, `#6366f1`, `#a855f7`, `#8b5cf6`, `indigo-`, `purple-`, `violet-`).
3. `ColorSwatch` renders accessible label, active ring when selected, and diagonal hairline + `disabled` attribute when `status === 'out_of_stock'`.

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run tests/design-tokens.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement `tokens.css`, `globals.css`, `layout.tsx`, and tactile UI primitives**

Follow `motionsites-web-builder/references/craft.md` + `hallmark` + `anti-ai-design`:
- Warm cotton paper `#F7F5F0`, warm mineral charcoal `#181715`, `1px` hairline borders, subtle SVG `feTurbulence` grain overlay at `0.035` opacity (`pointer-events: none`), upright roman display headings (`Cormorant Garamond` weight 500/600 `font-style: normal`), `Plus Jakarta Sans` body, and `JetBrains Mono` (`tabular-nums`) for indices, prices, minimums, and totals.

- [ ] **Step 4: Run test to verify it passes**

Run: `npx vitest run tests/design-tokens.test.ts`
Expected: PASS

---

### Task 5: Editorial Storefront, Product Detail Sheet/Route, Smart Cart & Support Channel

**Files:**
- Create: `ProyectoCatalogo/src/components/store/ProductCell.tsx`
- Create: `ProyectoCatalogo/src/components/store/ProductDrawer.tsx`
- Create: `ProyectoCatalogo/src/components/store/CartDrawer.tsx`
- Create: `ProyectoCatalogo/src/components/store/PoliciesSheet.tsx`
- Create: `ProyectoCatalogo/src/components/store/CatalogExperience.tsx`
- Create: `ProyectoCatalogo/src/app/(store)/page.tsx`
- Create: `ProyectoCatalogo/src/app/(store)/p/[slug]/page.tsx`
- Test: `ProyectoCatalogo/tests/storefront.test.tsx`

**Interfaces:**
- Consumes: `CatalogProduct`, `StoreConfigRow`, `CategoryRow`, `evaluateCart`, `buildWhatsAppOrderUrl`, `buildWhatsAppSupportUrl`, `POST /api/cart/validate`.
- Produces:
  - Complete editorial storefront at `/` and standalone shareable product page at `/p/[slug]` with server-rendered OpenGraph metadata (title, price summary, product image) for rich WhatsApp link previews.

- [ ] **Step 1: Write failing storefront interaction tests (`tests/storefront.test.tsx`)**

Test with `@testing-library/react`:
1. Instant search and category filtering narrow displayed references without page reload and update the live editorial index counter (`0X REFERENCIAS`).
2. Out-of-stock products show `AGOTADO` and prevent adding to order; products with colors disable `out_of_stock` color swatches and start quantity at `product.minQuantity`.
3. Adding items updates the Smart Cart: below global wholesale threshold in `hybrid` mode shows exact remaining units to unlock wholesale; reaching threshold switches line prices to `wholesalePrice` and displays total savings.
4. In `wholesale`-only mode, the WhatsApp dispatch button stays disabled with clear guidance until `wholesaleMinTotalUnits` is reached.
5. Support & Policies bar opens commercial norms (`policiesText`) and exposes a clean WhatsApp Support link without floating neon clutter.

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run tests/storefront.test.tsx`
Expected: FAIL

- [ ] **Step 3: Implement storefront components and SSR routes (`/` and `/p/[slug]`)**

Craft an unmistakable lookbook/showroom layout:
- Top hairline rules strip (`rulesBannerText` + live reference count + sale mode badge).
- Asymmetric editorial masthead (brand wordmark/logo, search input, horizontal category index `01 Todos · 02 ...`, discrete `Normas y Soporte` trigger, and inverse pill `Pedido (N)`).
- Architectural `1px` shared-border product grid (`minmax(0, 1fr)` tracks per Hallmark Gate 50 so mobile 320px/375px never overflows; featured items span 2 columns on desktop with split editorial photo + technical spec layout).
- Smooth `motion/react` slide-over `ProductDrawer` & `CartDrawer` persisted in `localStorage` with zero layout shift on mount and live `/api/cart/validate` check right before launching WhatsApp.

- [ ] **Step 4: Run test to verify it passes**

Run: `npx vitest run tests/storefront.test.tsx`
Expected: PASS

---

### Task 6: Mobile-First Integrated Admin Panel (`/admin`)

**Files:**
- Create: `ProyectoCatalogo/src/components/admin/AdminNav.tsx`
- Create: `ProyectoCatalogo/src/components/admin/AdminInventoryClient.tsx`
- Create: `ProyectoCatalogo/src/components/admin/ProductForm.tsx`
- Create: `ProyectoCatalogo/src/components/admin/CategoriesClient.tsx`
- Create: `ProyectoCatalogo/src/components/admin/SettingsForm.tsx`
- Create: `ProyectoCatalogo/src/app/admin/login/page.tsx`
- Create: `ProyectoCatalogo/src/app/admin/page.tsx`
- Create: `ProyectoCatalogo/src/app/admin/products/new/page.tsx`
- Create: `ProyectoCatalogo/src/app/admin/products/[id]/page.tsx`
- Create: `ProyectoCatalogo/src/app/admin/categories/page.tsx`
- Create: `ProyectoCatalogo/src/app/admin/settings/page.tsx`
- Test: `ProyectoCatalogo/tests/admin.test.tsx`

**Interfaces:**
- Consumes: `/api/auth/*`, `/api/admin/products*`, `/api/admin/categories*`, `/api/admin/settings`, `/api/admin/upload`.
- Produces:
  - Protected `/admin` workspace usable single-handed on mobile or desktop for full catalog maintenance and white-label customization.

- [ ] **Step 1: Write failing admin UI tests (`tests/admin.test.tsx`)**

Test:
1. `AdminInventoryClient` filters products by search/status, triggers 1-tap `Disponible / Agotado` toggle (`PATCH /api/admin/products/[id]/quick`), and toggles individual color stock chips inline.
2. `ProductForm` validates required fields, adds/removes color variants with preset & custom hex swatches, uploads images via `/api/admin/upload`, and submits full payload.
3. `SettingsForm` switches `saleMode` (`retail` / `wholesale` / `hybrid`), selects curated `accentTheme`, edits WhatsApp numbers and commercial rules, and previews the generated WhatsApp test link.

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run tests/admin.test.tsx`
Expected: FAIL

- [ ] **Step 3: Implement `/admin` pages and interactive client components**

Keep the exact same warm editorial craft inside `/admin` (no generic dark admin template!): crisp hairline tables/cards on desktop that collapse cleanly to thumb-friendly action rows on mobile (`>= 44px` touch targets), clear feedback states (`loading`, `saved`, `error`), and server-side session guard redirecting unauthenticated visits to `/admin/login`.

- [ ] **Step 4: Run test to verify it passes**

Run: `npx vitest run tests/admin.test.tsx`
Expected: PASS

---

### Task 7: Production Build, Visual Screenshot QA (`shoot.py`), Hallmark/Anti-AI Audit & Documentation

**Files:**
- Create: `ProyectoCatalogo/README.md`
- Modify: Any visual/responsive refinement discovered during screenshot QA

- [ ] **Step 1: Run complete automated test suite & production build**

Run (inside `ProyectoCatalogo`):
```bash
npm test
npm run build
```
Expected: All Vitest test suites PASS (0 failures) and `next build` succeeds with 0 TypeScript or route errors.

- [ ] **Step 2: Visual Screenshot & Responsive Audit (`motionsites-web-builder` + `hallmark` + `anti-ai-design`)**

Start the app locally, capture desktop (`1440px`) and mobile (`375px` / `320px`) views of the storefront, product detail drawer, smart cart, and `/admin` panel (using `motionsites-web-builder/scripts/shoot.py` or Playwright/browser inspection), and verify:
1. Zero horizontal overflow at `320px`, `375px`, `414px`, and `768px`.
2. Contrast meets WCAG AA; tabular numerals align cleanly; zero purple/dark-slate AI tropes; zero italic display headers.
3. Fix any visual defects found and re-capture once to confirm.

- [ ] **Step 3: Write clear Spanish white-label maintenance & cloning guide (`ProyectoCatalogo/README.md`)**

Document local quickstart (`npm install`, `.env`, `npm run dev`), `/admin` credentials setup, local/VPS vs. free 24/7 cloud deployment (Vercel + Turso + Cloudinary), and the 3-minute checklist to clone `ProyectoCatalogo` for a new wholesale or retail client.
