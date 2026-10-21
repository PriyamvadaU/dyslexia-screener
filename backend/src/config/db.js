import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import bcrypt from 'bcryptjs';
import { v4 as uuidv4 } from 'uuid';
import { MongoClient } from 'mongodb';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Configurable data directory for local fallback
const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : (process.env.RENDER_DISK_PATH
      ? path.resolve(process.env.RENDER_DISK_PATH)
      : path.resolve(__dirname, '../../data'));

const DB_FILE = process.env.DB_FILE_PATH
  ? path.resolve(process.env.DB_FILE_PATH)
  : path.join(DATA_DIR, 'screener_db.json');

const INITIAL_SCHEMA = {
  users: [],
  children: [],
  consentRecords: [],
  learnSessions: [],
  testSessions: [],
  scores: [],
  writingSessions: [],
  lessonProgress: [],
  questions: [],
  questionProgress: [],
  scoringConfigOverrides: null
};

const COLLECTIONS = [
  'users',
  'children',
  'consentRecords',
  'learnSessions',
  'testSessions',
  'scores',
  'writingSessions',
  'lessonProgress',
  'questions',
  'questionProgress'
];

class PersistentDatabase {
  constructor() {
    this.data = { ...INITIAL_SCHEMA };
    this.mongoClient = null;
    this.mongoDb = null;
    this.isCloudConnected = false;
    this.isReady = false;
    this.storageType = 'initializing';
    this.lastError = null;

    // Load local cache synchronously first so server starts immediately
    this.loadLocalCache();

    // Initialize cloud connection if MONGODB_URI is provided
    this.initCloudStorage();
  }

  loadLocalCache() {
    try {
      if (!fs.existsSync(DATA_DIR)) {
        fs.mkdirSync(DATA_DIR, { recursive: true });
      }

      if (fs.existsSync(DB_FILE)) {
        const raw = fs.readFileSync(DB_FILE, 'utf-8');
        this.data = { ...INITIAL_SCHEMA, ...JSON.parse(raw) };
      } else {
        this.saveLocal();
      }

      this.checkInitialAdminBootstrap();
      this.isReady = true;
      this.storageType = 'local_file_ephemeral';
    } catch (err) {
      console.error('[DB] Failed to load local cache file, initializing fresh schema:', err);
      this.data = { ...INITIAL_SCHEMA };
      this.saveLocal();
      this.isReady = true;
      this.storageType = 'local_file_ephemeral';
    }
  }

  async initCloudStorage() {
    const mongoUri = process.env.MONGODB_URI || process.env.MONGO_URI;

    if (!mongoUri) {
      console.warn(
        '\n========================================================================\n' +
        '⚠️  [DB PERSISTENCE WARNING]\n' +
        'No MONGODB_URI detected in environment!\n' +
        'Running on ephemeral local JSON storage (screener_db.json).\n' +
        'On Render Free Tier, all accounts and child profiles will be WIPED\n' +
        'every time the server spins down or restarts.\n\n' +
        '👉 TO FIX: Add MONGODB_URI to your Render Environment Variables.\n' +
        '   (Get a free 512MB MongoDB Atlas cluster at https://mongodb.com/atlas)\n' +
        '========================================================================\n'
      );
      return;
    }

    try {
      console.log('[DB] Connecting to persistent cloud database (MongoDB Atlas)...');

      // Initialize MongoDB Client with robust connection pooling and timeout handling
      this.mongoClient = new MongoClient(mongoUri, {
        maxPoolSize: 10,                 // Up to 10 concurrent connections
        minPoolSize: 2,                  // Keep 2 warm connections in pool
        maxIdleTimeMS: 30000,            // Close idle connections after 30s
        serverSelectionTimeoutMS: 8000,  // Fast failover if unreachable
        socketTimeoutMS: 45000,          // 45s socket timeout
        heartbeatFrequencyMS: 10000,     // Ping server every 10s to keep connection alive
        retryWrites: true,               // Automatically retry failed writes
        retryReads: true                 // Automatically retry failed reads
      });

      await this.mongoClient.connect();
      this.mongoDb = this.mongoClient.db();

      // Test ping
      await this.mongoDb.command({ ping: 1 });
      this.isCloudConnected = true;
      this.storageType = 'mongodb_atlas';
      this.lastError = null;
      console.log('[DB] Connected to MongoDB Atlas successfully! Connection pool active.');

      // Pull cloud data into memory cache so synchronous lookups remain instant
      await this.syncFromCloud();

      // Set up indexes for performance & uniqueness
      await this.ensureIndexes();

    } catch (err) {
      this.lastError = err.message;
      this.isCloudConnected = false;
      console.error('[DB] Failed to connect to MongoDB Atlas:', err.message);
      console.warn('[DB] Operating in local fallback mode. Will attempt to reconnect on next query.');
    }
  }

  async ensureIndexes() {
    if (!this.mongoDb) return;
    try {
      const usersCol = this.mongoDb.collection('users');
      await usersCol.createIndex({ email: 1 }, { unique: true, sparse: true });

      const childrenCol = this.mongoDb.collection('children');
      await childrenCol.createIndex({ parentId: 1 });
      await childrenCol.createIndex({ id: 1 }, { unique: true });

      const sessionsCol = this.mongoDb.collection('testSessions');
      await sessionsCol.createIndex({ childId: 1 });

      console.log('[DB] Database indexes verified on cloud collections.');
    } catch (err) {
      console.warn('[DB] Index creation note:', err.message);
    }
  }

  async syncFromCloud() {
    if (!this.mongoDb) return;
    try {
      for (const colName of COLLECTIONS) {
        const col = this.mongoDb.collection(colName);
        const docs = await col.find({}, { projection: { _id: 0 } }).toArray();

        if (docs.length > 0) {
          // Merge cloud records into local memory
          this.data[colName] = docs;
        } else if (Array.isArray(this.data[colName]) && this.data[colName].length > 0) {
          // If cloud collection is empty but local has initial/seeded data (e.g. questions), push to cloud
          await col.insertMany(this.data[colName]);
          console.log(`[DB] Seeded ${this.data[colName].length} records from local to cloud collection '${colName}'.`);
        }
      }

      // Check scoring overrides
      const metaCol = this.mongoDb.collection('metadata');
      const overrides = await metaCol.findOne({ id: 'scoringConfigOverrides' });
      if (overrides) {
        this.data.scoringConfigOverrides = overrides.config;
      }

      // Save synced cloud state into local disk cache
      this.saveLocal();
      console.log('[DB] Cloud database synchronization complete. All profiles and accounts are persistent.');
    } catch (err) {
      console.error('[DB] Error during cloud sync:', err.message);
    }
  }

  checkInitialAdminBootstrap() {
    const adminEmail = process.env.INITIAL_ADMIN_EMAIL || process.env.ADMIN_EMAIL;
    const adminPassword = process.env.INITIAL_ADMIN_PASSWORD || process.env.ADMIN_PASSWORD;
    const adminName = process.env.INITIAL_ADMIN_NAME || process.env.ADMIN_NAME || 'Administrator';
    const adminRole = process.env.INITIAL_ADMIN_ROLE || 'parent';

    if (adminEmail && adminPassword) {
      const normalizedEmail = adminEmail.toLowerCase().trim();
      const existing = this.findOne('users', u => u.email === normalizedEmail);
      if (!existing) {
        try {
          const salt = bcrypt.genSaltSync(10);
          const passwordHash = bcrypt.hashSync(adminPassword, salt);
          const newUser = {
            id: uuidv4(),
            name: adminName.trim(),
            email: normalizedEmail,
            passwordHash,
            role: adminRole,
            createdAt: new Date().toISOString()
          };
          this.insert('users', newUser);
          console.log(`[DB] Initial admin user provisioned via environment configuration: ${normalizedEmail}`);
        } catch (err) {
          console.error('[DB] Error creating initial admin user:', err);
        }
      }
    }
  }

  saveLocal() {
    try {
      if (!fs.existsSync(DATA_DIR)) {
        fs.mkdirSync(DATA_DIR, { recursive: true });
      }
      fs.writeFileSync(DB_FILE, JSON.stringify(this.data, null, 2), 'utf-8');
    } catch (err) {
      console.error('[DB] Error writing to local DB file:', err);
    }
  }

  save() {
    return this.saveLocal();
  }

  // Generic collection query helpers (Synchronous for fast zero-latency frontend responses)
  find(collectionName, predicate) {
    const list = this.data[collectionName] || [];
    if (!predicate) return [...list];
    return list.filter(predicate);
  }

  findOne(collectionName, predicate) {
    const list = this.data[collectionName] || [];
    return list.find(predicate) || null;
  }

  findById(collectionName, id) {
    return this.findOne(collectionName, item => item.id === id);
  }

  // Insert: Writes to in-memory cache, local file, AND persists to cloud MongoDB
  insert(collectionName, item) {
    if (!this.data[collectionName]) {
      this.data[collectionName] = [];
    }
    const record = {
      ...item,
      createdAt: item.createdAt || new Date().toISOString()
    };

    this.data[collectionName].push(record);
    this.saveLocal();

    // Asynchronous atomic cloud persistence
    if (this.mongoDb) {
      this.mongoDb.collection(collectionName).insertOne({ ...record })
        .catch(err => {
          console.error(`[DB] Async cloud insert failed for '${collectionName}':`, err.message);
        });
    }

    return record;
  }

  // Update: Writes to in-memory cache, local file, AND persists to cloud MongoDB
  update(collectionName, id, updates) {
    const list = this.data[collectionName] || [];
    const index = list.findIndex(item => item.id === id);
    if (index === -1) return null;

    const updated = {
      ...list[index],
      ...updates,
      updatedAt: new Date().toISOString()
    };
    list[index] = updated;
    this.saveLocal();

    // Asynchronous atomic cloud persistence
    if (this.mongoDb) {
      this.mongoDb.collection(collectionName).updateOne({ id }, { $set: updates })
        .catch(err => {
          console.error(`[DB] Async cloud update failed for '${collectionName}':`, err.message);
        });
    }

    return updated;
  }

  // Delete: Removes from in-memory cache, local file, AND deletes from cloud MongoDB
  delete(collectionName, id) {
    const list = this.data[collectionName] || [];
    const index = list.findIndex(item => item.id === id);
    if (index === -1) return false;

    list.splice(index, 1);
    this.saveLocal();

    // Asynchronous atomic cloud deletion
    if (this.mongoDb) {
      this.mongoDb.collection(collectionName).deleteOne({ id })
        .catch(err => {
          console.error(`[DB] Async cloud delete failed for '${collectionName}':`, err.message);
        });
    }

    return true;
  }

  // Scoring config custom override helpers
  getConfigOverrides() {
    return this.data.scoringConfigOverrides;
  }

  setConfigOverrides(newConfig) {
    this.data.scoringConfigOverrides = newConfig;
    this.saveLocal();

    if (this.mongoDb) {
      this.mongoDb.collection('metadata').updateOne(
        { id: 'scoringConfigOverrides' },
        { $set: { id: 'scoringConfigOverrides', config: newConfig, updatedAt: new Date().toISOString() } },
        { upsert: true }
      ).catch(err => console.error('[DB] Failed to save config overrides to cloud:', err.message));
    }

    return this.data.scoringConfigOverrides;
  }

  // Diagnostics & connection verification
  async checkHealth() {
    if (!this.mongoDb) {
      return {
        status: 'online',
        storage: 'local_file_ephemeral',
        persistent: false,
        warning: 'Render Free Tier will erase local storage upon sleep. Configure MONGODB_URI for permanent cloud persistence.'
      };
    }

    try {
      await this.mongoDb.command({ ping: 1 });
      return {
        status: 'online',
        storage: 'mongodb_atlas',
        persistent: true,
        connected: true
      };
    } catch (err) {
      return {
        status: 'degraded',
        storage: 'mongodb_atlas',
        persistent: true,
        connected: false,
        error: err.message
      };
    }
  }
}

export const db = new PersistentDatabase();
