import express from 'express';
import cookieParser from 'cookie-parser';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomUUID } from 'node:crypto';
import savesRouter from './routes/saves.js';
import sessionRouter from './routes/session.js';
import './data.js'; // eager-load cartridge

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC_DIR = path.resolve(__dirname, '..', 'public');

const app = express();
app.use(express.json());
app.use(cookieParser());

app.use((req, res, next) => {
  let pid = req.cookies.playerId;
  if (!pid) {
    pid = randomUUID();
    res.cookie('playerId', pid, { maxAge: 365 * 24 * 3600 * 1000, httpOnly: true, sameSite: 'lax' });
  }
  req.playerId = pid;
  next();
});

app.use('/api/saves', savesRouter);
app.use('/api/session', sessionRouter);

app.use(express.static(PUBLIC_DIR));

const port = Number(process.env.PORT) || 3000;
app.listen(port, () => {
  // eslint-disable-next-line no-console
  console.log(`Black Tower runtime on http://localhost:${port}`);
});
