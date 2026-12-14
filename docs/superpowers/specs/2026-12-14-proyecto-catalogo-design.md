# Especificación de Diseño: ProyectoCatalogo (Plantilla Maestra de Catálogo Mayorista y Detal)

- **Fecha:** 2026-12-14
- **Carpeta objetivo del proyecto:** `ProyectoCatalogo/`
- **Estado:** Validado en sesión de brainstorming

---

## 1. Propósito y Alcance

`ProyectoCatalogo` es una plantilla web white-label reutilizable diseñada para desplegar catálogos comerciales de alta velocidad orientados a ventas **al detal, mayoristas o mixtas**, con cierre de pedidos y atención al cliente directamente por **WhatsApp**.

### Objetivos Clave
1. **Mantenimiento simple desde celular o PC:** Panel `/admin` integrado para subir fotos, actualizar precios detal/mayorista, definir colores disponibles, ajustar normas de cantidad mínima y marcar productos o colores como agotados en un toque.
2. **Reutilización rápida (White-Label):** Un solo repositorio autocontenido donde cambiar logo, nombre comercial, teléfonos de WhatsApp, moneda, reglas mayoristas y paleta curada toma minutos desde `/admin/settings`.
3. **Rendimiento móvil y vistas previas en WhatsApp:** Renderizado híbrido en servidor (SSR/ISR) con metadatos OpenGraph dinámicos y búsqueda/filtrado instantáneo en el cliente sin recargas.
4. **Identidad visual 0% genérica:** Diseño editorial/comercial táctil regido por `motionsites-web-builder` (`vell-lookbook` + `craft.md`), `hallmark` y `anti-ai-design`, eliminando por completo paletas moradas/índigo, fondos negros/azul-oscuro de plantillas SaaS, tarjetas infladas con sombras difusas y copy robótico.

### Fuera de Alcance (YAGNI)
- Pasarelas de pago bancarias en línea (el cierre comercial ocurre vía pedido estructurado en WhatsApp).
- Cuentas de usuario/comprador con registro obligatorio.
- Multi-tenancy complejo en una sola base de datos (cada negocio desplegado mantiene su propia instancia limpia y aislada).

---

## 2. Arquitectura Técnica

### Stack Principal
- **Framework Full-Stack:** Next.js (App Router) con TypeScript estricto.
- **Estilos y Tokens:** CSS Variables semánticas bloqueadas (`src/styles/tokens.css`) + Tailwind CSS configurado exclusivamente sobre dichos tokens.
- **Movimiento:** `motion/react` para transiciones táctiles medidas (drawers, cambio de galería, barra de progreso mayorista) con soporte obligatorio para `prefers-reduced-motion`.
- **Base de Datos:** SQLite mediante `@libsql/client` + **Drizzle ORM**.
  - **Modo Local / VPS:** Archivo local `file:./data/local.db` (funciona sin cuentas externas al clonar).
  - **Modo Nube Gratuita (24/7 sin hibernación):** Conexión directa a Turso mediante `TURSO_DATABASE_URL` y `TURSO_AUTH_TOKEN`.
- **Almacenamiento de Imágenes Híbrido (`ImageStorageAdapter`):**
  - Compresión y redimensionado automático a WebP (`max 1400px`, calidad `82`) al subir fotos desde el móvil o PC.
  - Si `CLOUDINARY_URL` está configurada, sube a Cloudinary CDN; en caso contrario, almacena en `public/uploads/` para operación 100% local o en VPS.
- **Autenticación Administrativa:** Sesión ligera mediante cookie `httpOnly` firmada con `HMAC-SHA256` (`ADMIN_SESSION_SECRET`) validada contra `ADMIN_PASSWORD`.

### Estructura de Directorios (`ProyectoCatalogo/`)
```text
ProyectoCatalogo/
├── data/                        # Base SQLite local (ignorada en git salvo seed)
├── drizzle/                     # Migraciones SQL generadas por Drizzle
├── public/
│   └── uploads/                 # Imágenes subidas en modo local/VPS
├── src/
│   ├── app/
│   │   ├── (store)/             # Vitrina pública editorial y vista de producto
│   │   ├── admin/               # Panel administrativo móvil/PC (/admin, /admin/login, /admin/settings)
│   │   └── api/                 # Endpoints REST internos (auth, upload, products, cart/validate, settings)
│   ├── components/
│   │   ├── store/               # Cabecera de normas, retícula editorial, celda de producto, drawer de producto, carrito WhatsApp, barra de soporte
│   │   ├── admin/               # Controles rápidos de stock/precio, uploader móvil, gestor de colores y ajustes
│   │   └── ui/                  # Primitivas táctiles con estados interactivos completos
│   ├── db/
│   │   ├── schema.ts            # Esquema Drizzle
│   │   ├── index.ts             # Cliente dual LibSQL (local / Turso)
│   │   └── seed.ts              # Datos iniciales realistas para demostración inmediata
│   ├── lib/
│   │   ├── pricing/             # Motor puro de cálculo detal/mayorista y validación de mínimos
│   │   ├── whatsapp/            # Constructor y codificador de mensajes de pedido y soporte
│   │   ├── storage/             # Adaptador híbrido Local / Cloudinary + compresión de imagen
│   │   └── auth/                # Firma y verificación de sesión administrativa
│   └── styles/
│       └── tokens.css           # Sistema de tokens OKLCH/hex editoriales y temas curados
└── tests/                       # Suite Vitest (unidad/integración) y verificación visual
```

---

## 3. Modelo de Datos (`src/db/schema.ts`)

### 3.1 `store_config` (Fila única `id = 1`)
| Campo | Tipo | Descripción |
|---|---|---|
| `id` | `integer` PK | Fijo en `1` |
| `storeName` | `text` | Nombre visible de la marca o distribuidora |
| `tagline` | `text` | Subtítulo editorial corto |
| `logoUrl` | `text` nullable | Logo opcional (si es nulo, usa wordmark tipográfico limpio) |
| `accentTheme` | `text` | Paleta curada: `'terracotta'` \| `'olive'` \| `'ochre'` \| `'mineral'` |
| `whatsappOrderPhone` | `text` | Número internacional sin `+` para recibir pedidos (ej. `573001234567`) |
| `whatsappSupportPhone` | `text` | Número para dudas/soporte (puede coincidir con el de pedidos) |
| `supportGreeting` | `text` | Mensaje base al abrir chat de soporte |
| `currencySymbol` | `text` | Símbolo monetario (por defecto `'$'`) |
| `currencyLocale` | `text` | Formato numérico (por defecto `'es-CO'`) |
| `saleMode` | `text` | `'retail'` (solo detal) \| `'wholesale'` (solo mayorista) \| `'hybrid'` (ambos) |
| `wholesaleMinTotalUnits` | `integer` | Unidades totales surtidas en el carrito para activar/permitir mayorista (ej. `6`) |
| `wholesaleMinTotalAmount` | `integer` | Monto mínimo global opcional (`0` si solo aplica por unidades) |
| `rulesBannerText` | `text` | Franja informativa superior (ej. `"Mayorista desde 6 uds surtidas · Despachos nacionales"`) |
| `policiesText` | `text` | Normas completas de compra mínima, tiempos, cambios y soporte |
| `updatedAt` | `integer` | Timestamp Unix |

### 3.2 `categories`
| Campo | Tipo | Descripción |
|---|---|---|
| `id` | `integer` PK | Autoincremental |
| `name` | `text` | Nombre de la categoría |
| `slug` | `text` unique | Identificador URL/filtro |
| `sortOrder` | `integer` | Orden de aparición |
| `isActive` | `integer` (bool) | Visible en vitrina |

### 3.3 `products`
| Campo | Tipo | Descripción |
|---|---|---|
| `id` | `integer` PK | Autoincremental |
| `categoryId` | `integer` FK | Referencia a `categories.id` |
| `name` | `text` | Nombre comercial del producto |
| `slug` | `text` unique | URL amigable para compartir por WhatsApp (`/p/[slug]`) |
| `sku` | `text` nullable | Código corto opcional de referencia |
| `description` | `text` | Descripción clara de materiales, medidas y detalles |
| `retailPrice` | `integer` | Precio unitario al detal (≥ 0) |
| `wholesalePrice` | `integer` nullable | Precio unitario mayorista (≥ 0; requerido si `saleMode === 'wholesale'`) |
| `minQuantity` | `integer` | Cantidad mínima obligatoria para esta referencia (por defecto `1`) |
| `isFeatured` | `integer` (bool) | Destaque de doble columna en retícula editorial |
| `status` | `text` | `'active'` \| `'out_of_stock'` \| `'hidden'` |
| `createdAt` | `integer` | Timestamp Unix |
| `updatedAt` | `integer` | Timestamp Unix |

### 3.4 `product_images`
| Campo | Tipo | Descripción |
|---|---|---|
| `id` | `integer` PK | Autoincremental |
| `productId` | `integer` FK | Cascada al eliminar producto |
| `url` | `text` | Ruta local `/uploads/...` o URL CDN |
| `altText` | `text` | Texto alternativo accesible |
| `sortOrder` | `integer` | `0` es portada principal |

### 3.5 `product_colors`
| Campo | Tipo | Descripción |
|---|---|---|
| `id` | `integer` PK | Autoincremental |
| `productId` | `integer` FK | Cascada al eliminar producto |
| `name` | `text` | Nombre del color (ej. `"Arena"`, `"Terracota"`, `"Verde Oliva"`) |
| `hexCode` | `text` | Color visual validado (`#RRGGBB`) |
| `status` | `text` | `'available'` \| `'out_of_stock'` |
| `sortOrder` | `integer` | Orden de muestra |

---

## 4. Motor de Reglas Comerciales y WhatsApp

### 4.1 Reglas de Disponibilidad y Colores
1. Un producto está **efectivamente agotado** si `product.status === 'out_of_stock'` **o** si posee filas en `product_colors` y todas tienen `status === 'out_of_stock'`.
2. Si un producto tiene colores registrados, el comprador **debe seleccionar un color disponible** antes de agregar al carrito. Cada línea del carrito se identifica por `(productId, colorId | null)`.
3. Los colores con `status === 'out_of_stock'` se muestran en la tarjeta y en el detalle con una línea diagonal fina (`1px`), opacidad reducida y `disabled`, comunicando qué tonos existen aunque estén temporalmente sin stock.

### 4.2 Reglas de Cantidad Mínima y Tarifas (`src/lib/pricing/engine.ts`)
- **Mínimo por referencia (`product.minQuantity`):**
  - Al agregar un producto al carrito, el contador inicia en `product.minQuantity`.
  - No se permite reducir la cantidad de esa línea entre `1` y `minQuantity - 1` (o se mantiene en `>= minQuantity`, o se elimina del carrito). Si el mismo producto se pide en varios colores, `minQuantity` se evalúa sobre la **suma de unidades de ese producto** en el carrito para permitir surtir colores de la misma referencia.
- **Evaluación global según `saleMode`:**
  1. **`retail` (Solo Detal):** Aplica `retailPrice` a todas las líneas. El pedido es válido en cuanto cada producto en el carrito cumple su `minQuantity`.
  2. **`wholesale` (Solo Mayorista):** Aplica `wholesalePrice ?? retailPrice`. El botón de enviar pedido a WhatsApp permanece bloqueado con mensaje exacto hasta que:
     - Cada producto cumpla su `minQuantity`, **y**
     - `totalUnits >= wholesaleMinTotalUnits`, **y**
     - `subtotal >= wholesaleMinTotalAmount` (cuando sea `> 0`).
  3. **`hybrid` (Mixto Detal + Mayorista):**
     - Siempre permite enviar el pedido si cada producto cumple su `minQuantity`.
     - Si el carrito cumple `totalUnits >= wholesaleMinTotalUnits` (y `wholesaleMinTotalAmount` si `> 0`), **activa automáticamente la tarifa `wholesalePrice`** en todos los productos que tengan precio mayorista, mostrando el ahorro aplicado.
     - Si aún no cumple el umbral global, calcula con `retailPrice` y muestra en la barra de progreso exactamente cuántas unidades o monto faltan para desbloquear el precio mayorista.

### 4.3 Integración con WhatsApp (Pedidos y Soporte)
- **Formato del mensaje de pedido (`src/lib/whatsapp/message.ts`):**
  ```text
  HOLA, QUIERO REALIZAR ESTE PEDIDO — [NOMBRE TIENDA]
  Modalidad aplicada: MAYORISTA (8 uds)

  01. Bolso Lino Crudo [Arena] (SKU: BL-01)
      4 uds x $38.000 = $152.000
  02. Camisa Algodón [Oliva]
      4 uds x $45.000 = $180.000

  TOTAL ESTIMADO: $332.000
  Cliente: [Nombre opcional] · Ciudad: [Ciudad opcional]
  ```
- **Revalidación previa al envío:** Antes de abrir `https://wa.me/...`, el cliente consulta `POST /api/cart/validate` con los IDs y cantidades actuales. Si un producto o color pasó a `out_of_stock` o cambió su precio/mínimo mientras el comprador navegaba, actualiza el carrito y muestra un aviso puntual antes de redirigir.
- **Canal de Soporte y Normas:**
  - Barra/acceso discreto de **Soporte y Normas** (nunca un globo verde estridente tapando precios): permite leer el modal/panel de normas comerciales (`policiesText`) o abrir chat directo con `whatsappSupportPhone` prellenado con `supportGreeting` (y el nombre/link del producto si el cliente lo abre desde una ficha específica).

---

## 5. Dirección Visual 0% Genérica (`motionsites-web-builder` + `hallmark` + `anti-ai-design`)

### 5.1 Referencia Base y Composición
- **Ancla estética:** Inspirada en el orden editorial de `vell-lookbook` y las reglas numéricas de `craft.md` (MotionSites), traducidas a un showroom mayorista/detal luminoso, táctil y veloz.
- **Composición sin plantillas IA:**
  - Primera regla CSS en `html, body`: fondo papel cálido (`--bg-paper`) y `overflow-x: clip` (cero flash blanco y cero desborde horizontal en móvil).
  - Barra superior fina con normas activas (`rulesBannerText`) e índice de catálogo en vivo (`24 REFERENCIAS DISPONIBLES`).
  - Cabecera editorial sobria: marca a la izquierda, navegación de categorías y buscador instantáneo integrados en retícula de `1px`, disparador de Normas/Soporte y botón táctil del Pedido (`PEDIDO (0)` con contador tabular).
  - Retícula arquitectónica con bordes finos de `1px` (`--border-hairline`), donde las celdas comparten líneas divisorias limpias como un pliego impreso (sin tarjetas flotantes `rounded-2xl` ni `shadow-lg` repetitivas). Las referencias `isFeatured` ocupan 2 columnas en desktop con composición asimétrica imagen + ficha técnica.

### 5.2 Paleta y Tokens Bloqueados (`tokens.css`)
Quedan estrictamente prohibidos tonos morados/violetas/índigos, negros fríos o pizarras oscuras SaaS (`#0f172a`, `#111827`, `#000000`) y degradados decorativos.

- `--bg-paper`: `#F7F5F0` (papel algodón cálido)
- `--bg-surface`: `#EFECE4` (piedra/lino secundario)
- `--bg-elevated`: `#FAF9F6` (paneles/drawers)
- `--ink-primary`: `#181715` (carbón mineral cálido, contraste > 14:1)
- `--ink-secondary`: `#5C5852`
- `--ink-muted`: `#8A847A`
- `--border-hairline`: `rgba(24, 23, 21, 0.12)`
- `--border-strong`: `rgba(24, 23, 21, 0.28)`
- **Temas curados de acento (`data-accent`):**
  - `terracotta` (por defecto): `#9E472A`
  - `olive`: `#3B523E`
  - `ochre`: `#8A5A1E`
  - `mineral`: `#35434A`
- El acento se restringe a máximo 3 roles: acción primaria de confirmación, indicador de tarifa mayorista activa y punto de estado seleccionado.
- Capa global sutil de textura física (`SVG feTurbulence`, `opacity: 0.035`, `pointer-events: none`).

### 5.3 Tipografía y Micro-interacciones
- **3 roles tipográficos (`next/font/google`):**
  - `--font-display`: Serif/Grotesk editorial en romano (`font-style: normal`, sin palabras en cursiva dentro de encabezados, `tracking: -0.03em`, `line-height: 0.98`).
  - `--font-sans`: Lectura limpia para descripciones, filtros y panel `/admin`.
  - `--font-mono`: Índices (`01 / 12`), SKUs, etiquetas `MÍN. 3 UDS`, `AGOTADO` y todos los precios/totales con `font-variant-numeric: tabular-nums`.
- **Estados interactivos completos:** Todos los controles implementan `default`, `hover`, `:focus-visible`, `:active` (`scale(0.98)`), `disabled`, y estados `loading`/`error`/`success` en acciones asíncronas.
- **Movimiento:** Curva `cubic-bezier(0.22, 1, 0.36, 1)` para entradas y drawers; rama `@media (prefers-reduced-motion: reduce)` que desactiva desplazamientos manteniendo visibilidad inmediata.

---

## 6. Panel de Administración (`/admin`)

Diseñado mobile-first para que el dueño del negocio pueda operarlo con el pulgar desde el teléfono:
1. **`/admin/login`:** Campo único de clave maestra con bloqueo temporal simple tras intentos fallidos consecutivos.
2. **`/admin` (Inventario rápido):**
   - Filtro instantáneo por texto, categoría o estado (`Todos`, `Disponibles`, `Agotados`).
   - Cada fila muestra miniatura, nombre, precios actuales, mínimo y un **interruptor de 1 toque `Disponible / Agotado`** + chips de sus colores (tocables para agotar/habilitar un color puntual sin abrir otra página).
3. **`/admin/products/new` y `/admin/products/[id]`:**
   - Subida de múltiples fotos desde cámara o galería con reordenamiento y borrado.
   - Campos validados: nombre, SKU opcional, categoría, descripción, precio detal, precio mayorista, cantidad mínima, destacado y estado.
   - Constructor visual de colores disponibles (selector de color + muestras frecuentes + nombre + switch de stock).
4. **`/admin/categories`:** Crear, renombrar, ordenar y ocultar categorías.
5. **`/admin/settings`:** Formulario completo de personalización white-label (`store_config`), vista previa instantánea del tema curado y botón para probar el enlace de WhatsApp configurado.

---

## 7. Estrategia de Pruebas y Verificación

1. **TDD Unitario (Vitest):**
   - `tests/pricing.test.ts`: Cálculo detal/mayorista en los 3 modos (`retail`, `wholesale`, `hybrid`), mínimos por referencia surtiendo varios colores, umbrales globales por unidades y por monto, y bloqueo de agotados.
   - `tests/whatsapp.test.ts`: Formato exacto del mensaje, codificación URL segura de caracteres especiales y enlaces de soporte.
   - `tests/auth-and-validation.test.ts`: Firma/verificación de cookies de `/admin` y esquemas Zod de entrada para productos y configuración.
2. **Integración de API y Base de Datos:**
   - Pruebas sobre SQLite en memoria verificando CRUD de productos, toggle rápido de agotado por producto/color y endpoint `POST /api/cart/validate`.
3. **Verificación Visual y Responsiva (`shoot.py` + `hallmark` + `anti-ai-design`):**
   - Ejecución real del servidor y capturas en anchos móviles (`375px`) y escritorio (`1280px` / `1440px`), revisando ausencia de scroll horizontal (`320px–768px`), contraste WCAG AA, ausencia de "AI slop" y funcionamiento completo de vitrina, carrito y `/admin`.
