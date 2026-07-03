/**
 * Progress indicator widget.
 *
 * Displays a step-by-step progress view showing the K8s pod creation
 * lifecycle: quota validation, PVC creation, Pod creation, image pull,
 * kernel registration, and readiness.
 */

import React, { useState, useEffect } from 'react';

/**
 * Progress step definition.
 */
export interface IProgressStep {
  label: string;
  description: string;
  status: 'pending' | 'active' | 'done' | 'error';
}

/**
 * Props for the ProgressIndicator component.
 */
export interface IProgressIndicatorProps {
  currentStep: number;
  stepMessage?: string;
  errorMessage?: string | null;
  podName?: string;
  namespace?: string;
}

/**
 * All possible progress steps for kernel allocation.
 */
export const PROGRESS_STEPS: IProgressStep[] = [
  {
    label: 'Validating Quota',
    description: 'Checking user resource limits',
    status: 'pending',
  },
  {
    label: 'Creating PVC',
    description: 'Setting up persistent storage',
    status: 'pending',
  },
  {
    label: 'Creating Pod',
    description: 'Scheduling kernel container on K8s',
    status: 'pending',
  },
  {
    label: 'Pod Starting',
    description: 'Pulling image and starting container',
    status: 'pending',
  },
  {
    label: 'Registering Kernel',
    description: 'Connecting to kernel gateway',
    status: 'pending',
  },
  {
    label: 'Kernel Ready',
    description: 'Kernel is ready to execute code',
    status: 'pending',
  },
];

/**
 * Progress indicator component.
 *
 * Shows a vertical list of steps with visual indicators for
 * completed, active, pending, and errored states.
 */
export const ProgressIndicator: React.FC<IProgressIndicatorProps> = ({
  currentStep,
  stepMessage,
  errorMessage,
  podName,
  namespace,
}) => {
  const [elapsed, setElapsed] = useState(0);

  // Track elapsed time
  useEffect(() => {
    if (currentStep >= PROGRESS_STEPS.length || errorMessage) {
      return;
    }
    const interval = setInterval(() => {
      setElapsed((e) => e + 1);
    }, 1000);
    return () => clearInterval(interval);
  }, [currentStep, errorMessage]);

  // Build steps with current status
  const steps: IProgressStep[] = PROGRESS_STEPS.map((step, index) => {
    if (errorMessage) {
      return {
        ...step,
        status: index < currentStep ? 'done' : index === currentStep ? 'error' : 'pending',
      };
    }
    if (index < currentStep) {
      return { ...step, status: 'done' };
    }
    if (index === currentStep) {
      return { ...step, status: 'active' };
    }
    return { ...step, status: 'pending' };
  });

  const isComplete = currentStep >= PROGRESS_STEPS.length - 1 && !errorMessage;
  const hasError = !!errorMessage;

  return (
    <div className="notebook-ide-progress">
      <div className="notebook-ide-progress-header">
        <h3>
          {hasError
            ? 'Allocation Failed'
            : isComplete
            ? 'Kernel Ready!'
            : 'Allocating Kernel...'}
        </h3>
        {!isComplete && !hasError && (
          <span className="notebook-ide-progress-timer">
            {Math.floor(elapsed / 60)}:{(elapsed % 60).toString().padStart(2, '0')}
          </span>
        )}
      </div>

      {(podName || namespace) && (
        <div className="notebook-ide-progress-pod-info">
          {podName && <span>Pod: {podName}</span>}
          {namespace && <span>Namespace: {namespace}</span>}
        </div>
      )}

      {stepMessage && !hasError && (
        <div className="notebook-ide-progress-message">{stepMessage}</div>
      )}

      {errorMessage && (
        <div className="notebook-ide-error-banner">
          <span className="notebook-ide-error-icon">!</span>
          <span>{errorMessage}</span>
        </div>
      )}

      <div className="notebook-ide-progress-steps">
        {steps.map((step, index) => (
          <div
            key={index}
            className={`notebook-ide-progress-step ${step.status}`}
          >
            <div className="notebook-ide-progress-step-indicator">
              {step.status === 'done' && <span>&#10003;</span>}
              {step.status === 'active' && <span className="notebook-ide-spinner" />}
              {step.status === 'error' && <span>&#10007;</span>}
              {step.status === 'pending' && <span>{index + 1}</span>}
            </div>
            <div className="notebook-ide-progress-step-content">
              <div className="notebook-ide-progress-step-label">
                {step.label}
              </div>
              <div className="notebook-ide-progress-step-description">
                {step.description}
              </div>
            </div>
          </div>
        ))}
      </div>

      {isComplete && (
        <div className="notebook-ide-progress-success">
          Kernel is ready! You can now run your code.
        </div>
      )}
    </div>
  );
};
