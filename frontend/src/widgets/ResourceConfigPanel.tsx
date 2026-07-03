/**
 * Resource configuration panel widget.
 *
 * A React widget that displays a form for selecting K8s resource
 * specifications (CPU, memory, GPU, image) before allocating a kernel.
 */

import React, { useState, useEffect, useCallback } from 'react';
import { IResourceSpec } from '../api/backend-client';

/**
 * Props for the ResourceConfigPanel component.
 */
export interface IResourceConfigPanelProps {
  specs: IResourceSpec[];
  defaultSpec?: string;
  onAllocate: (specName: string) => void;
  onCancel: () => void;
  isLoading?: boolean;
  error?: string | null;
}

/**
 * Resource configuration panel component.
 *
 * Displays a list of available resource specs as selectable cards.
 * Users choose a spec and click "Allocate" to start the kernel creation process.
 */
export const ResourceConfigPanel: React.FC<IResourceConfigPanelProps> = ({
  specs,
  defaultSpec,
  onAllocate,
  onCancel,
  isLoading = false,
  error = null,
}) => {
  const [selectedSpec, setSelectedSpec] = useState<string>(
    defaultSpec || specs[0]?.name || 'small'
  );

  // Update selected spec when default changes
  useEffect(() => {
    if (defaultSpec && specs.some((s) => s.name === defaultSpec)) {
      setSelectedSpec(defaultSpec);
    }
  }, [defaultSpec, specs]);

  const handleAllocate = useCallback(() => {
    onAllocate(selectedSpec);
  }, [selectedSpec, onAllocate]);

  const selected = specs.find((s) => s.name === selectedSpec);

  return (
    <div className="notebook-ide-resource-config">
      <div className="notebook-ide-resource-config-header">
        <h3>Allocate Kernel Resources</h3>
        <p>Select a resource configuration for your kernel container:</p>
      </div>

      {error && (
        <div className="notebook-ide-error-banner">
          <span className="notebook-ide-error-icon">!</span>
          <span>{error}</span>
        </div>
      )}

      <div className="notebook-ide-spec-grid">
        {specs.map((spec) => (
          <div
            key={spec.name}
            className={`notebook-ide-spec-card ${
              selectedSpec === spec.name ? 'selected' : ''
            } ${spec.gpu > 0 ? 'has-gpu' : ''}`}
            onClick={() => !isLoading && setSelectedSpec(spec.name)}
          >
            <div className="notebook-ide-spec-card-header">
              <span className="notebook-ide-spec-display-name">
                {spec.display_name}
              </span>
              {spec.gpu > 0 && (
                <span className="notebook-ide-gpu-badge">GPU</span>
              )}
            </div>
            <div className="notebook-ide-spec-details">
              <div className="notebook-ide-spec-row">
                <span className="notebook-ide-spec-label">CPU:</span>
                <span className="notebook-ide-spec-value">{spec.cpu}</span>
              </div>
              <div className="notebook-ide-spec-row">
                <span className="notebook-ide-spec-label">Memory:</span>
                <span className="notebook-ide-spec-value">{spec.memory}</span>
              </div>
              {spec.gpu > 0 && (
                <div className="notebook-ide-spec-row">
                  <span className="notebook-ide-spec-label">GPU:</span>
                  <span className="notebook-ide-spec-value">{spec.gpu}</span>
                </div>
              )}
              <div className="notebook-ide-spec-row">
                <span className="notebook-ide-spec-label">Image:</span>
                <span className="notebook-ide-spec-value">{spec.image}</span>
              </div>
            </div>
            {spec.description && (
              <div className="notebook-ide-spec-description">
                {spec.description}
              </div>
            )}
          </div>
        ))}
      </div>

      {selected && (
        <div className="notebook-ide-spec-summary">
          <strong>Selected: {selected.display_name}</strong>
          <span>
            {selected.cpu} CPU, {selected.memory} RAM
            {selected.gpu > 0 ? `, ${selected.gpu} GPU` : ''}
          </span>
        </div>
      )}

      <div className="notebook-ide-resource-config-actions">
        <button
          className="notebook-ide-btn notebook-ide-btn-cancel"
          onClick={onCancel}
          disabled={isLoading}
        >
          Cancel
        </button>
        <button
          className="notebook-ide-btn notebook-ide-btn-allocate"
          onClick={handleAllocate}
          disabled={isLoading || !selectedSpec}
        >
          {isLoading ? 'Allocating...' : 'Allocate Kernel'}
        </button>
      </div>
    </div>
  );
};
