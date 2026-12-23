import { apiClient } from '../../lib/api/client';
import type {
  AiCapabilities,
  DuplicateReportList,
  ImageAnalysis,
  PaginatedReports,
  Report,
  ReportCategory,
  ReportCreatePayload,
  ReportImage,
  ReportListParams,
  ReportUpdatePayload,
  VerificationHistoryItem,
  VerificationSubmitPayload,
  VoteSummary,
  VoteValue,
} from './types';

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000';

export function imageAbsoluteUrl(url: string): string {
  if (/^https?:\/\//.test(url)) {
    return url;
  }
  return `${API_BASE_URL}${url}`;
}

export async function fetchCategories(): Promise<ReportCategory[]> {
  const { data } = await apiClient.get<ReportCategory[]>('/api/v1/categories');
  return data;
}

export async function fetchReports(
  params: ReportListParams = {},
): Promise<PaginatedReports> {
  const { data } = await apiClient.get<PaginatedReports>('/api/v1/reports', {
    params,
  });
  return data;
}

export async function fetchMyReports(
  params: ReportListParams = {},
): Promise<PaginatedReports> {
  const { data } = await apiClient.get<PaginatedReports>('/api/v1/reports/mine', {
    params,
  });
  return data;
}

export async function fetchReport(reportId: string): Promise<Report> {
  const { data } = await apiClient.get<Report>(`/api/v1/reports/${reportId}`);
  return data;
}

export async function createReport(
  payload: ReportCreatePayload,
): Promise<Report> {
  const { data } = await apiClient.post<Report>('/api/v1/reports', payload);
  return data;
}

export async function updateReport(
  reportId: string,
  payload: ReportUpdatePayload,
): Promise<Report> {
  const { data } = await apiClient.patch<Report>(
    `/api/v1/reports/${reportId}`,
    payload,
  );
  return data;
}

export async function deleteReport(reportId: string): Promise<void> {
  await apiClient.delete(`/api/v1/reports/${reportId}`);
}

export async function uploadReportImages(
  reportId: string,
  files: File[],
  onProgress?: (percent: number) => void,
): Promise<ReportImage[]> {
  const formData = new FormData();
  for (const file of files) {
    formData.append('files', file);
  }
  const { data } = await apiClient.post<ReportImage[]>(
    `/api/v1/reports/${reportId}/images`,
    formData,
    {
      timeout: 60_000,
      onUploadProgress: (event) => {
        if (onProgress && event.total) {
          onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
        }
      },
    },
  );
  return data;
}

export async function analyzeReportImage(
  reportId: string,
  imageId: string,
): Promise<ImageAnalysis> {
  const { data } = await apiClient.post<ImageAnalysis>(
    `/api/v1/reports/${reportId}/images/${imageId}/analyze`,
    undefined,
    { timeout: 120_000 },
  );
  return data;
}

export async function fetchAiCapabilities(): Promise<AiCapabilities> {
  const { data } = await apiClient.get<AiCapabilities>('/api/v1/ai/capabilities');
  return data;
}

export async function submitVerification(
  reportId: string,
  payload: VerificationSubmitPayload,
): Promise<Report> {
  const { data } = await apiClient.post<Report>(
    `/api/v1/reports/${reportId}/verifications`,
    payload,
  );
  return data;
}

export async function fetchVerificationHistory(
  reportId: string,
): Promise<VerificationHistoryItem[]> {
  const { data } = await apiClient.get<VerificationHistoryItem[]>(
    `/api/v1/reports/${reportId}/verifications`,
  );
  return data;
}

export async function setReportVote(
  reportId: string,
  vote: VoteValue,
): Promise<VoteSummary> {
  const { data } = await apiClient.put<VoteSummary>(
    `/api/v1/reports/${reportId}/vote`,
    { vote },
  );
  return data;
}

export async function removeReportVote(reportId: string): Promise<VoteSummary> {
  const { data } = await apiClient.delete<VoteSummary>(
    `/api/v1/reports/${reportId}/vote`,
  );
  return data;
}

export async function fetchDuplicateReports(params: {
  category_id: string;
  latitude: number;
  longitude: number;
  radius_m?: number;
}): Promise<DuplicateReportList> {
  const { data } = await apiClient.get<DuplicateReportList>(
    '/api/v1/reports/duplicates',
    { params },
  );
  return data;
}
