/**
 * Kernel status plugin.
 *
 * Displays a status bar item showing the current kernel/pod status.
 * Tracks allocation state, pod phase, and provides quick actions
 * for releasing the kernel.
 */

import {
  JupyterFrontEnd,
  JupyterFrontEndPlugin,
} from '@jupyterlab/application';
import { IStatusBar } from '@jupyterlab/statusbar';
import { INotebookTracker } from '@jupyterlab/notebook';
import { ReactWidget } from '@jupyterlab/apputils';
import { Widget } from '@lumino/widgets';
import React, { useState, useEffect } from 'react';
import { BackendClient, IKernelStatus } from '../api/backend-client';

/**
 * Status bar item showing kernel/pod status.
 */
const KernelStatusBarItem: React.FC<{
  status: IKernelStatus | null;
  isAllocating: boolean;
  onRelease: () => void;
}> = ({ status, isAllocating, onRelease }) => {
  const [showMenu, setShowMenu] = useState(false);

  if (isAllocating) {
    return (
      <div className="notebook-ide-status-item allocating">
        <span className="notebook-ide-status-icon spinner" />
        <span>Allocating kernel...</span>
      </div>
    );
  }

  if (!status) {
    return (
      <div className="notebook-ide-status-item no-kernel">
        <span className="notebook-ide-status-icon">o</span>
        <span>No kernel</span>
      </div>
    );
  }

  const phaseClass = status.phase.toLowerCase();
  const phaseIcon =
    status.phase === 'Running' ? '\u25CF' :
    status.phase === 'Pending' ? '\u25CB' :
    status.phase === 'Failed' ? '\u2715' : 'o';

  return (
    <div
      className={`notebook-ide-status-item ${phaseClass}`}
      onClick={() => setShowMenu(!showMenu)}
    >
      <span className="notebook-ide-status-icon">{phaseIcon}</span>
      <span>{status.phase === 'Running' ? 'Kernel active' : status.phase}</span>
      {status.resource_spec && (
        <span className="notebook-ide-status-spec">({status.resource_spec})</span>
      )}
      {showMenu && (
        <div className="notebook-ide-status-menu">
          <div className="notebook-ide-status-menu-item">
            <strong>Kernel:</strong> {status.kernel_id || 'N/A'}
          </div>
          <div className="notebook-ide-status-menu-item">
            <strong>Pod:</strong> {status.pod_name || 'N/A'}
          </div>
          <div className="notebook-ide-status-menu-item">
            <strong>Namespace:</strong> {status.namespace || 'N/A'}
          </div>
          <div className="notebook-ide-status-menu-item">
            <strong>Image:</strong> {status.image || 'N/A'}
          </div>
          <div className="notebook-ide-status-menu-item">
            <strong>Last activity:</strong> {status.last_activity || 'N/A'}
          </div>
          <hr />
          <button
            className="notebook-ide-status-menu-action"
            onClick={(e) => {
              e.stopPropagation();
              onRelease();
              setShowMenu(false);
            }}
          >
            Release Kernel
          </button>
        </div>
      )}
    </div>
  );
};

/**
 * Kernel status plugin.
 *
 * Adds a status bar widget that shows the current kernel/pod state
 * and provides quick access to release the kernel.
 */
export const kernelStatusPlugin: JupyterFrontEndPlugin<void> = {
  id: 'notebook-ide:kernel-status',
  autoStart: true,
  requires: [INotebookTracker],
  optional: [IStatusBar],
  activate: (
    app: JupyterFrontEnd,
    tracker: INotebookTracker,
    statusBar: IStatusBar | null
  ) => {
    console.log('Notebook IDE: kernel-status plugin activated');

    const client = new BackendClient();
    let currentKernelId: string | null = null;
    let isAllocating = false;
    let pollInterval: ReturnType<typeof setInterval> | null = null;

    const statusWidget = ReactWidget.create(
      <KernelStatusBarItem
        status={null}
        isAllocating={false}
        onRelease={async () => {
          if (currentKernelId) {
            await client.releaseKernel(currentKernelId);
            currentKernelId = null;
            updateWidget();
          }
        }}
      />
    );

    statusWidget.addClass('notebook-ide-status-widget');

    if (statusBar) {
      statusBar.registerStatusItem('notebook-ide:kernel-status', {
        item: statusWidget,
        align: 'right',
        rank: 50,
        isActive: () => tracker.currentWidget !== null,
      });
    }

    function updateWidget(status: IKernelStatus | null = null) {
      // Re-render the widget with new status
      const newWidget = ReactWidget.create(
        <KernelStatusBarItem
          status={status}
          isAllocating={isAllocating}
          onRelease={async () => {
            if (currentKernelId) {
              try {
                await client.releaseKernel(currentKernelId);
              } catch (err) {
                console.error('Failed to release kernel:', err);
              }
              currentKernelId = null;
              stopPolling();
              updateWidget();
            }
          }}
        />
      );
      newWidget.addClass('notebook-ide-status-widget');
      if (statusBar) {
        statusBar.registerStatusItem('notebook-ide:kernel-status', {
          item: newWidget,
          align: 'right',
          rank: 50,
          isActive: () => tracker.currentWidget !== null,
        });
      }
    }

    function startPolling(kernelId: string) {
      stopPolling();
      pollInterval = setInterval(async () => {
        if (!currentKernelId) {
          stopPolling();
          return;
        }
        try {
          const status = await client.getKernelStatus(currentKernelId);
          updateWidget(status);

          // Send keep-alive
          await client.keepAlive(currentKernelId);

          // Stop polling if pod is no longer running
          if (status.phase === 'Failed' || status.phase === 'NotFound') {
            currentKernelId = null;
            stopPolling();
            updateWidget();
          }
        } catch (err) {
          console.error('Failed to poll kernel status:', err);
        }
      }, 5000); // Poll every 5 seconds
    }

    function stopPolling() {
      if (pollInterval) {
        clearInterval(pollInterval);
        pollInterval = null;
      }
    }

    // Listen for notebook changes to check for active kernels
    tracker.currentChanged.connect(async (_, panel) => {
      if (!panel) {
        currentKernelId = null;
        stopPolling();
        updateWidget();
        return;
      }

      // Check if there's an active kernel for this notebook
      try {
        const { kernels } = await client.listKernels();
        if (kernels.length > 0) {
          currentKernelId = kernels[0].kernel_id;
          startPolling(currentKernelId);
          updateWidget(kernels[0]);
        } else {
          currentKernelId = null;
          stopPolling();
          updateWidget();
        }
      } catch (err) {
        console.error('Failed to list kernels:', err);
        updateWidget();
      }
    });

    // Expose allocate method via commands
    app.commands.addCommand('notebook-ide:allocate-kernel', {
      label: 'Allocate Kernel',
      execute: () => {
        // The run-interceptor plugin handles the actual allocation flow
        app.commands.execute('notebook-ide:show-resource-dialog').catch(() => {});
      },
    });

    // Release kernel command
    app.commands.addCommand('notebook-ide:release-kernel', {
      label: 'Release Kernel',
      execute: async () => {
        if (currentKernelId) {
          await client.releaseKernel(currentKernelId);
          currentKernelId = null;
          stopPolling();
          updateWidget();
        }
      },
    });

    // Show quota command
    app.commands.addCommand('notebook-ide:show-quota', {
      label: 'Show Quota',
      execute: async () => {
        try {
          const quota = await client.getQuota();
          const msg = `Quota for ${quota.user_id}:
  Pods: ${quota.usage.active_pods}/${quota.limits.max_pods}
  Memory: ${quota.usage.total_memory || '0'}/${quota.limits.max_memory}
  GPU: ${quota.usage.total_gpu}/${quota.limits.max_gpu}
  CPU: ${quota.usage.total_cpu || '0'}/${quota.limits.max_cpu}`;
          alert(msg);
        } catch (err) {
          console.error('Failed to get quota:', err);
        }
      },
    });
  },
};

export default kernelStatusPlugin;
