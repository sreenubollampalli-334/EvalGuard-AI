export type ProjectRole = "OWNER" | "DEVELOPER" | "REVIEWER";

export interface User {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Project {
  id: string;
  owner_id: string;
  name: string;
  description: string | null;
  slug: string;
  my_role: ProjectRole;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectMember {
  id: string;
  project_id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: ProjectRole;
  created_at: string;
  updated_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface ApiErrorBody {
  error?: {
    code?: string;
    message?: string;
    request_id?: string | null;
    details?: Array<{ loc?: string[]; msg?: string; type?: string }>;
  };
}
