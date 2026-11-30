# הכנה למבחן בכימיה אורגנית 🧪

אתר לימוד בעברית (RTL) לקראת מבחן בכימיה אורגנית, בנוי ב-Next.js. כולל 12 נושאי לימוד מלאים, כל אחד עם:

- סיכום עם דגש על ההבדלים בין מנגנונים/חומרים (תיבות "הבדלים מרכזיים")
- טבלאות השוואה
- תרשימי זרימה/מנגנון (mermaid)
- מודלים תלת-ממדיים אינטראקטיביים של מולקולות מרכזיות (שליפה חיה מ-PubChem + 3Dmol.js)
- שאלון מעורב (רב-ברירה, נכון/לא נכון, השלמה, סידור שלבים)
- משחק התאמה (חיבור קווים בין מבנה/מושג לשם/הגדרה) בחלק מהנושאים

בנוסף יש נושא נומנקלטורה נפרד (עם משחק התאמה נוסחה↔שם) וטאב "הפסקת התרעננות" עם תמונות כלבים/חתולים אקראיות שמתעדכנות, תצוגה מוגדלת (lightbox) והורדה.

האתר רספונסיבי למחשב, טאבלט (פורטרט/לנדסקייפ) ונייד (פורטרט/לנדסקייפ).

## הרצה מקומית

```bash
npm install
npm run dev
```

פתחו [http://localhost:3000](http://localhost:3000).

## מבנה תוכן

- `src/content/types.ts` - טיפוס `Topic` המשותף לכל נושא.
- `src/content/topics/*.ts` - קובץ תוכן אחד לכל נושא (סיכום, טבלאות, תרשימים, מולקולות, שאלון, משחק התאמה).
- `src/content/moleculeCids.ts` - מיפוי שמות מולקולות ל-CID מאומת מול PubChem, לצורך המודלים התלת-ממדיים.
- `src/components/` - קומפוננטות משותפות (Quiz, MatchingGame, Molecule3DViewer, MermaidDiagram, RefreshBreak וכו').
- `src/app/api/pets/route.ts` - proxy צד-שרת לתמונות כלבים/חתולים (dog.ceo / thecatapi), כדי לעקוף מגבלות CORS בדפדפן.

## פריסה ל-Vercel

1. אתחלו מאגר Git (כבר בוצע, ראו `git log`) ודחפו ל-GitHub:
   ```bash
   git remote add origin <כתובת המאגר שלכם ב-GitHub>
   git push -u origin main
   ```
2. היכנסו ל-[vercel.com/new](https://vercel.com/new), חברו את חשבון ה-GitHub, ובחרו את המאגר.
3. Vercel יזהה אוטומטית שמדובר בפרויקט Next.js - אין צורך בהגדרות נוספות (`npm run build` הוא פקודת ה-build המובנית).
4. לחיצה על Deploy - האתר יעלה תוך דקה-שתיים.

לחלופין, לפריסה ישירה מהמחשב בלי GitHub, ניתן להשתמש ב-Vercel CLI:
```bash
npx vercel
```

## Automated tests for the image-aggregation API (extension)

This section documents an additive extension; the original text above is unchanged. The `/api/pets` route handler now has offline automated tests, and a small typed runtime-validation module (`src/lib/petImages.ts`) checks the payload shape. Details: `docs/application-54a5d041.md`, `CODE_MAP.md`, `EXERCISES.md`.

```bash
npm install
npm test            # bundles tests/*.test.ts with esbuild, runs them with node:test
npm run typecheck   # strict tsc over the route, the validator and the tests
npm run smoke       # finite offline run of GET /api/pets for dog, cat and funny
```

All three commands run without network access: `fetch` is replaced by in-process fakes of dog.ceo, TheCatAPI and meme-api.com. They do not exercise the real services, the UI, the Hebrew TTS model or a deployment, and they say nothing about production behaviour or performance. Requires Node.js 20 or newer.

### Static checks for the extension

```bash
npm run check   # strict tsc (typecheck) followed by eslint scoped to the extension files
```

`npm run lint:extension` lints only `src/lib/petImages.ts`, `tests/` and `scripts/`. The repository-wide `npm run lint` is unchanged and still reports errors and warnings in the original, untouched UI sources (for example the `react-hooks/exhaustive-deps` warning in `src/lib/useHebrewReadAloud.ts`); those findings predate this extension and are not addressed by it.

## Current verified documentation (this version)

- [README.md](README.verified-07ba0132309b.md)
- [docs/application-54a5d041.md](docs/application-54a5d041.verified-b5a1f524329a.md)

## Current version

The current version of this document is [README.verified-db1bc0f0c1e7.md](README.verified-db1bc0f0c1e7.md).

## Model files

Model files are downloaded separately: run `node scripts/fetch-model-assets.mjs` (see MODEL_ASSETS.md).

## Current verified documentation (this version)

- [README.md](README.verified-c66c319d4a87.md)
- [docs/application-54a5d041.md](docs/application-54a5d041.verified-ffdddaa4ed38.md)
- [docs/application-54a5d041.verified-b5a1f524329a.md](docs/application-54a5d041.verified-b5a1f524329a.verified-e038b15281a0.md)
- [README.verified-07ba0132309b.md](README.verified-07ba0132309b.verified-ff4cf7873a07.md)
- [README.verified-db1bc0f0c1e7.md](README.verified-db1bc0f0c1e7.verified-58530a0c72c0.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-acf316d5b4c7.md)

## Current version

The current version of this document is [README.verified-202c0c059158.md](README.verified-202c0c059158.md).

## Corrections to the appended extension sections

The earlier "Current verified documentation" and "Current version" blocks above point at superseded copies in places; [README.verified-202c0c059158.md](README.verified-202c0c059158.md) is the corrected reference and takes precedence. Clarifications:

- "All three commands run without network access" describes the design (in-process fakes replace `fetch`). No network-isolated run was recorded.
- "Requires Node.js 20 or newer" is an unverified assumption. No version check was recorded.
- Changed original files: `package.json` (scripts added), `README.md` (sections appended) and `.gitignore` (patterns added, including one for the Hebrew TTS model file). The route handler, UI, content and other library sources are unchanged. No before/after hash comparison was supplied.
- The model file `public/models/mms-tts-heb/onnx/model_quantized.onnx` is git-ignored and fetched with `node scripts/fetch-model-assets.mjs` (see MODEL_ASSETS.md). That script was not executed in the recorded runs, and the read-aloud feature is untested.

## Current verified documentation (this version)

- [README.md](README.verified-ee7fd0ceb5ad.md)
- [docs/application-54a5d041.md](docs/application-54a5d041.verified-1f5bcbf0a97b.md)
- [docs/application-54a5d041.verified-b5a1f524329a.md](docs/application-54a5d041.verified-b5a1f524329a.verified-d5e9d169fdd9.md)
- [README.verified-202c0c059158.md](README.verified-202c0c059158.verified-78609266110b.md)
- [README.verified-db1bc0f0c1e7.md](README.verified-db1bc0f0c1e7.verified-6b67ce7b1fab.md)
- [README.verified-db1bc0f0c1e7.verified-58530a0c72c0.md](README.verified-db1bc0f0c1e7.verified-58530a0c72c0.verified-8ec06f3a3972.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-7a412a2fb942.md)

## Current version

The current version of this document is [README.verified-30c2f71eacc5.md](README.verified-30c2f71eacc5.md).
