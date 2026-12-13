export interface AuthStatus {
  setup_required: boolean;
  authenticated: boolean;
  username: string | null;
}

export interface Credentials {
  username: string;
  password: string;
}

export interface AuthUser {
  username: string;
}

export interface DatabaseInfo {
  engine: 'sqlite';
  journal_mode: string;
  revision: string | null;
}

export interface SystemInfo {
  name: string;
  version: string;
  python_version: string;
  database: DatabaseInfo;
  data_dir: string;
  data_dir_writable: boolean;
  master_key_configured: boolean;
  time: string;
}
