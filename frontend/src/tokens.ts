/**
 * Dependency injection tokens for Notebook IDE extension.
 *
 * These tokens are used with JupyterLab's dependency injection system
 * to provide services across plugins.
 */

import { Token } from '@lumino/coreutils';
import { INotebookTracker } from '@jupyterlab/notebook';

/**
 * Token for the backend API client.
 * Provides methods to call the notebook-ide backend REST API.
 */
export interface IBackendClient {
  getResourceSpecs(): Promise<any[]>;
  allocateKernel(spec: string, notebookPath?: string, kernelName?: string): Promise<any>;
  releaseKernel(kernelId: string): Promise<any>;
  getKernelStatus(kernelId: string): Promise<any>;
  getQuota(): Promise<any>;
  listKernels(): Promise<any>;
  keepAlive(kernelId: string): Promise<void>;
  getHealth(): Promise<any>;
}

export const IBackendClient = new Token<IBackendClient>(
  'notebook-ide:IBackendClient'
);

/**
 * Token for the kernel status tracker.
 * Tracks active kernels and their pod status.
 */
export interface IKernelStatusTracker {
  activeKernelId: string | null;
  activePodName: string | null;
  podPhase: string;
  serviceUrl: string | null;
  isAllocating: boolean;
  allocate(spec: string, notebookPath?: string): Promise<void>;
  release(): Promise<void>;
  refreshStatus(): Promise<void>;
}

export const IKernelStatusTracker = new Token<IKernelStatusTracker>(
  'notebook-ide:IKernelStatusTracker'
);

/**
 * Token for notebook tracker access.
 */
export const INotebookTrackerToken = new Token<INotebookTracker>(
  'notebook-ide:INotebookTracker'
);
