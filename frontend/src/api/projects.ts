import { apiRequest } from "./client";
import type {
  PaginatedResponse,
  Project,
  ProjectMember,
  ProjectRole,
} from "../types/api";

export async function listProjects(includeArchived = false): Promise<PaginatedResponse<Project>> {
  const query = includeArchived ? "?include_archived=true" : "";
  return apiRequest<PaginatedResponse<Project>>(`/api/v1/projects${query}`);
}

export async function createProject(payload: {
  name: string;
  description?: string;
  slug?: string;
}): Promise<Project> {
  return apiRequest<Project>("/api/v1/projects", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getProject(projectId: string): Promise<Project> {
  return apiRequest<Project>(`/api/v1/projects/${projectId}`);
}

export async function updateProject(
  projectId: string,
  payload: { name?: string; description?: string | null }
): Promise<Project> {
  return apiRequest<Project>(`/api/v1/projects/${projectId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function archiveProject(projectId: string): Promise<Project> {
  return apiRequest<Project>(`/api/v1/projects/${projectId}/archive`, {
    method: "POST",
  });
}

export async function listProjectMembers(
  projectId: string
): Promise<PaginatedResponse<ProjectMember>> {
  return apiRequest<PaginatedResponse<ProjectMember>>(`/api/v1/projects/${projectId}/members`);
}

export async function addProjectMember(
  projectId: string,
  payload: { email: string; role: ProjectRole }
): Promise<ProjectMember> {
  return apiRequest<ProjectMember>(`/api/v1/projects/${projectId}/members`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateProjectMemberRole(
  projectId: string,
  userId: string,
  role: ProjectRole
): Promise<ProjectMember> {
  return apiRequest<ProjectMember>(`/api/v1/projects/${projectId}/members/${userId}`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
}

export async function removeProjectMember(projectId: string, userId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/projects/${projectId}/members/${userId}`, {
    method: "DELETE",
  });
}
