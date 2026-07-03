/**
 * Backend API client for Notebook IDE.
 *
 * Provides methods to call the notebook-ide backend REST API
 * (/api/lazy-k8s/* endpoints).
 */

import { ServerConnection } from '@jupyterlab/services';
import { URLExt } from '@jupyterlab/coreutils';

/**
 * Response from the allocate endpoint.
 */
export interface IAllocateResponse {
  kernel_id: string;
  pod_name: string;
  namespace: string;
  status: string;
  service_url: string;
  progress: number;
  progress_message: string;
}

/**
 * Resource specification returned by the backend.
 */
export interface IResourceSpec {
  name: string;
  display_name: string;
  cpu: string;
  memory: string;
  gpu: number;
  image: string;
  description: string;
}

/**
 * Quota information.
 */
export interface IQuotaInfo {
  user_id: string;
  limits: {
    max_pods: number;
    max_memory: string;
    max_gpu: number;
    max_cpu: string;
  };
  usage: {
    active_pods: number;
    total_memory?: string;
    total_cpu?: string;
    total_gpu: number;
  };
  remaining: {
    pods: number;
    gpu: number;
  };
}

/**
 * Kernel status response.
 */
export interface IKernelStatus {
  kernel_id: string;
  pod_name: string;
  namespace: string;
  phase: string;
  status: string;
  created_at: string;
  service_url: string;
  image: string;
  resource_spec: string;
  last_activity: string;
  progress: number;
  progress_message: string;
}

/**
 * Backend client for the Notebook IDE REST API.
 *
 * Wraps all /api/lazy-k8s/* endpoints and provides typed responses.
 */
export class BackendClient {
  private _serverConnection: ServerConnection.ISettings;

  constructor() {
    this._serverConnection = ServerConnection.makeSettings();
  }

  /**
   * Make an API request to the notebook-ide backend.
   */
  private async _request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = URLExt.join(
      this._serverConnection.baseUrl,
      'api/lazy-k8s',
      endpoint
    );

    const response = await ServerConnection.makeRequest(
      url,
      options,
      this._serverConnection
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        `API request failed: ${response.status} ${response.statusText}` +
          (errorData.error ? ` - ${errorData.error}` : '')
      );
    }

    // Handle 204 No Content
    if (response.status === 204) {
      return {} as T;
    }

    return response.json();
  }

  /**
   * Get all available resource specifications.
   */
  async getResourceSpecs(): Promise<IResourceSpec[]> {
    const data = await this._request<{ specs: IResourceSpec[]; count: number }>(
      'resource-specs'
    );
    return data.specs;
  }

  /**
   * Allocate a kernel Pod with the given resource spec.
   */
  async allocateKernel(
    spec: string,
    notebookPath?: string,
    kernelName: string = 'python3'
  ): Promise<IAllocateResponse> {
    const body = JSON.stringify({
      resource_spec: spec,
      notebook_path: notebookPath || '',
      kernel_name: kernelName,
    });

    return this._request<IAllocateResponse>('allocate', {
      method: 'POST',
      body,
      headers: { 'Content-Type': 'application/json' },
    });
  }

  /**
   * Release (delete) a kernel Pod.
   */
  async releaseKernel(kernelId: string): Promise<{ kernel_id: string; message: string }> {
    return this._request(`release/${kernelId}`, {
      method: 'DELETE',
    });
  }

  /**
   * Get the status of a kernel Pod.
   */
  async getKernelStatus(kernelId: string): Promise<IKernelStatus> {
    return this._request<IKernelStatus>(`status/${kernelId}`, {
      method: 'GET',
    });
  }

  /**
   * List all active kernels for the current user.
   */
  async listKernels(): Promise<{ kernels: IKernelStatus[]; count: number }> {
    return this._request('kernels', { method: 'GET' });
  }

  /**
   * Send a keep-alive ping to prevent idle auto-recycle.
   */
  async keepAlive(kernelId: string): Promise<void> {
    await this._request(`keepalive/${kernelId}`, {
      method: 'POST',
    });
  }

  /**
   * Get the current user's quota and usage.
   */
  async getQuota(): Promise<IQuotaInfo> {
    return this._request<IQuotaInfo>('quota', { method: 'GET' });
  }

  /**
   * Check backend health.
   */
  async getHealth(): Promise<{
    status: string;
    k8s_available: boolean;
    gateway_url: string;
    active_pods: number;
    version: string;
  }> {
    return this._request('health', { method: 'GET' });
  }

  /**
   * Poll kernel status until it's ready or failed.
   */
  async waitForKernelReady(
    kernelId: string,
    timeoutMs: number = 120000,
    intervalMs: number = 2000
  ): Promise<IKernelStatus> {
    const startTime = Date.now();

    return new Promise((resolve, reject) => {
      const poll = async () => {
        if (Date.now() - startTime > timeoutMs) {
          reject(new Error('Timed out waiting for kernel to be ready'));
          return;
        }

        try {
          const status = await this.getKernelStatus(kernelId);

          if (status.phase === 'Running' && status.progress >= 5) {
            resolve(status);
            return;
          }

          if (status.phase === 'Failed' || status.phase === 'NotFound') {
            reject(new Error(`Kernel failed: ${status.phase}`));
            return;
          }

          setTimeout(poll, intervalMs);
        } catch (error) {
          reject(error);
        }
      };

      poll();
    });
  }
}
