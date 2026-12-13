import type {
  ApiErrorResponse,
  CategoriesCatalogResponse,
  CreateCategoryRequest,
  CreateCategoryResponse,
  DeleteCategoryResponse,
  IsoMonth,
  MonthExcludedResponse,
  MonthSummaryResponse,
  MonthTransactionsResponse,
  MonthsListResponse,
  PdfImportResponse,
  ProfileResponse,
  StatementType,
  UpdateMonthBudgetRequest,
  UpdateMonthBudgetResponse,
  UpdateProfileRequest,
  UpdateProfileResponse,
  UpdateTransactionCategoryRequest,
  UpdateTransactionCategoryResponse,
} from '../types/api';
import { supabase } from './supabase';

const rawApiBaseUrl = (
  import.meta.env.VITE_API_BASE_URL as string | undefined
)?.trim();

const API_BASE_URL = (rawApiBaseUrl || 'http://localhost:8000').replace(
  /\/+$/,
  '',
);

const DEFAULT_TIMEOUT_MS = 10_000;
const PDF_IMPORT_TIMEOUT_MS = 120_000;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

export function isAbortError(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === 'AbortError') ||
    (error instanceof Error && error.name === 'AbortError')
  );
}

export function getErrorMessage(
  error: unknown,
  fallback = 'Something went wrong. Please try again.',
): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

// ---------------------------------------------------------------------------
// Data-fetch health store (tracks non-200 / timed-out GET requests)
// ---------------------------------------------------------------------------

const failedGetResources = new Set<string>();
const dataFetchListeners = new Set<() => void>();

function notifyDataFetchListeners(): void {
  for (const listener of dataFetchListeners) {
    listener();
  }
}

function getResourceKey(path: string): string {
  const pathname = path.split('?')[0] ?? path;
  if (pathname === '/api/profile') return 'profile';
  if (pathname === '/api/months') return 'months';
  if (pathname === '/api/categories') return 'categories';
  if (/^\/api\/months\/[^/]+\/summary$/.test(pathname)) return 'month-summary';
  if (/^\/api\/months\/[^/]+\/transactions$/.test(pathname)) {
    return 'month-transactions';
  }
  if (/^\/api\/months\/[^/]+\/excluded$/.test(pathname)) {
    return 'month-excluded';
  }
  return pathname;
}

function markGetFailed(path: string): void {
  const key = getResourceKey(path);
  if (!failedGetResources.has(key)) {
    failedGetResources.add(key);
    notifyDataFetchListeners();
  }
}

function markGetSucceeded(path: string): void {
  const key = getResourceKey(path);
  if (failedGetResources.delete(key)) {
    notifyDataFetchListeners();
  }
}

export function clearDataFetchErrors(): void {
  if (failedGetResources.size > 0) {
    failedGetResources.clear();
    notifyDataFetchListeners();
  }
}

export function subscribeDataFetchError(listener: () => void): () => void {
  dataFetchListeners.add(listener);
  return () => {
    dataFetchListeners.delete(listener);
  };
}

export function getHasDataFetchError(): boolean {
  return failedGetResources.size > 0;
}

// ---------------------------------------------------------------------------
// Core request helper
// ---------------------------------------------------------------------------

let unauthorizedSignOutPromise: Promise<void> | null = null;

async function handleUnauthorized(): Promise<void> {
  clearDataFetchErrors();
  if (!unauthorizedSignOutPromise) {
    unauthorizedSignOutPromise = supabase.auth
      .signOut()
      .then(() => undefined)
      .catch(() => undefined)
      .finally(() => {
        unauthorizedSignOutPromise = null;
      });
  }
  await unauthorizedSignOutPromise;
}

function parseErrorPayload(
  payload: unknown,
  status: number,
): { code: string; message: string } {
  if (
    payload &&
    typeof payload === 'object' &&
    'error' in payload &&
    payload.error &&
    typeof payload.error === 'object'
  ) {
    const err = (payload as ApiErrorResponse).error;
    const code =
      typeof err.code === 'string' && err.code.trim()
        ? err.code
        : `HTTP_${status}`;
    const message =
      typeof err.message === 'string' && err.message.trim()
        ? err.message
        : `Request failed with status ${status}.`;
    return { code, message };
  }
  return {
    code: `HTTP_${status}`,
    message: `Request failed with status ${status}.`,
  };
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
}

async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const method = options.method ?? 'GET';
  const isGet = method === 'GET';

  const { data: sessionData, error: sessionError } =
    await supabase.auth.getSession();

  const accessToken = sessionData.session?.access_token;
  if (sessionError || !accessToken) {
    await handleUnauthorized();
    throw new ApiError(
      401,
      'UNAUTHORIZED',
      'Your session has expired. Please sign in again.',
    );
  }

  const headers = new Headers({
    Accept: 'application/json',
    Authorization: `Bearer ${accessToken}`,
  });

  let body: BodyInit | undefined;
  if (options.body !== undefined) {
    if (options.body instanceof FormData) {
      body = options.body;
    } else {
      headers.set('Content-Type', 'application/json');
      body = JSON.stringify(options.body);
    }
  }

  const requestController = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => {
    requestController.abort();
  };

  if (options.signal) {
    if (options.signal.aborted) {
      throw new DOMException('Aborted', 'AbortError');
    }
    options.signal.addEventListener('abort', onExternalAbort, { once: true });
  }

  const timeoutId = window.setTimeout(() => {
    timedOut = true;
    requestController.abort();
  }, options.timeoutMs ?? DEFAULT_TIMEOUT_MS);

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body,
      signal: requestController.signal,
    });
  } catch (error) {
    if (timedOut) {
      if (isGet) markGetFailed(path);
      throw new ApiError(408, 'TIMEOUT', 'Request timed out.');
    }
    if (isAbortError(error)) {
      throw error;
    }
    if (isGet) markGetFailed(path);
    throw new ApiError(0, 'NETWORK_ERROR', 'Network request failed.');
  } finally {
    window.clearTimeout(timeoutId);
    options.signal?.removeEventListener('abort', onExternalAbort);
  }

  let payload: unknown = null;
  const contentType = response.headers.get('content-type') ?? '';
  if (response.status !== 204 && contentType.includes('application/json')) {
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
  }

  if (response.status === 401) {
    await handleUnauthorized();
    const { code, message } = parseErrorPayload(payload, 401);
    throw new ApiError(401, code, message);
  }

  if (isGet) {
    if (response.status === 200) {
      markGetSucceeded(path);
    } else {
      markGetFailed(path);
    }
  }

  if (!response.ok) {
    const { code, message } = parseErrorPayload(payload, response.status);
    throw new ApiError(response.status, code, message);
  }

  return payload as T;
}

export const apiClient = {
  getProfile(signal?: AbortSignal): Promise<ProfileResponse> {
    return apiRequest<ProfileResponse>('/api/profile', { signal });
  },

  updateProfile(
    payload: UpdateProfileRequest,
    signal?: AbortSignal,
  ): Promise<UpdateProfileResponse> {
    return apiRequest<UpdateProfileResponse>('/api/profile', {
      method: 'PATCH',
      body: payload,
      signal,
    });
  },

  getMonths(signal?: AbortSignal): Promise<MonthsListResponse> {
    return apiRequest<MonthsListResponse>('/api/months', { signal });
  },

  getMonthSummary(
    month: IsoMonth,
    signal?: AbortSignal,
  ): Promise<MonthSummaryResponse> {
    return apiRequest<MonthSummaryResponse>(
      `/api/months/${encodeURIComponent(month)}/summary`,
      { signal },
    );
  },

  updateMonthBudget(
    month: IsoMonth,
    payload: UpdateMonthBudgetRequest,
    signal?: AbortSignal,
  ): Promise<UpdateMonthBudgetResponse> {
    return apiRequest<UpdateMonthBudgetResponse>(
      `/api/months/${encodeURIComponent(month)}/budget`,
      {
        method: 'PUT',
        body: payload,
        signal,
      },
    );
  },

  getMonthExcluded(
    month: IsoMonth,
    signal?: AbortSignal,
  ): Promise<MonthExcludedResponse> {
    return apiRequest<MonthExcludedResponse>(
      `/api/months/${encodeURIComponent(month)}/excluded`,
      { signal },
    );
  },

  getMonthTransactions(
    month: IsoMonth,
    params?: { categoryId?: string; search?: string },
    signal?: AbortSignal,
  ): Promise<MonthTransactionsResponse> {
    const query = new URLSearchParams();
    if (params?.categoryId) {
      query.set('categoryId', params.categoryId);
    }
    if (params?.search) {
      query.set('search', params.search);
    }
    const qs = query.toString();
    const path = `/api/months/${encodeURIComponent(month)}/transactions${qs ? `?${qs}` : ''}`;
    return apiRequest<MonthTransactionsResponse>(path, { signal });
  },

  updateTransactionCategory(
    transactionId: string,
    payload: UpdateTransactionCategoryRequest,
    signal?: AbortSignal,
  ): Promise<UpdateTransactionCategoryResponse> {
    return apiRequest<UpdateTransactionCategoryResponse>(
      `/api/transactions/${encodeURIComponent(transactionId)}`,
      {
        method: 'PATCH',
        body: payload,
        signal,
      },
    );
  },

  getCategories(signal?: AbortSignal): Promise<CategoriesCatalogResponse> {
    return apiRequest<CategoriesCatalogResponse>('/api/categories', { signal });
  },

  createCategory(
    payload: CreateCategoryRequest,
    signal?: AbortSignal,
  ): Promise<CreateCategoryResponse> {
    return apiRequest<CreateCategoryResponse>('/api/categories', {
      method: 'POST',
      body: payload,
      signal,
    });
  },

  deleteCategory(
    categoryId: string,
    signal?: AbortSignal,
  ): Promise<DeleteCategoryResponse> {
    return apiRequest<DeleteCategoryResponse>(
      `/api/categories/${encodeURIComponent(categoryId)}`,
      {
        method: 'DELETE',
        signal,
      },
    );
  },

  importPdfStatement(
    file: File,
    statementType: StatementType,
    signal?: AbortSignal,
  ): Promise<PdfImportResponse> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('statementType', statementType);
    return apiRequest<PdfImportResponse>('/api/imports/pdf', {
      method: 'POST',
      body: formData,
      signal,
      timeoutMs: PDF_IMPORT_TIMEOUT_MS,
    });
  },
};
