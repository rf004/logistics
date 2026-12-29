import React, { useEffect, useState, useRef } from 'react';
import {
  Database,
  Upload,
  FileSpreadsheet,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Download,
  RefreshCw,
  ArrowRight,
  Cpu,
  Layers,
  Eye,
} from 'lucide-react';
import PageHeader from '../components/layout/PageHeader';
import Card, { CardHeader, CardTitle, CardDescription, CardContent } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Badge from '../components/ui/Badge';
import Table, { TableHeader, TableBody, TableRow, TableHead, TableCell } from '../components/ui/Table';
import Skeleton, { TableSkeleton } from '../components/ui/Skeleton';
import EmptyState from '../components/ui/EmptyState';
import etlService from '../services/etlService';
import { useToast } from '../context/ToastContext';
import { formatDate } from '../utils/formatters';

const ETL_STAGES = [
  'CSV Extraction',
  'Schema Validation',
  'Data Cleaning',
  'Normalization',
  'MongoDB Storage',
];

export function DataManagement() {
  const { success, error, warning } = useToast();
  const fileInputRef = useRef(null);

  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [history, setHistory] = useState([]);
  const [activeResult, setActiveResult] = useState(null);
  const [previewRecords, setPreviewRecords] = useState([]);
  const [sparkSummary, setSparkSummary] = useState(null);
  const [runningSpark, setRunningSpark] = useState(false);

  const fetchHistory = async () => {
    try {
      setLoadingHistory(true);
      const items = await etlService.getHistory(20);
      setHistory(items);
    } catch (err) {
      error(err.message || 'Failed to load ETL execution history');
    } finally {
      setLoadingHistory(false);
    }
  };

  useEffect(() => {
    fetchHistory();
  }, []);

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (file) {
      if (!file.name.toLowerCase().endsWith('.csv')) {
        warning('Please select a valid .csv file');
        return;
      }
      setSelectedFile(file);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      warning('Select a CSV dataset first');
      return;
    }

    try {
      setUploading(true);
      setSparkSummary(null);
      const result = await etlService.uploadCsv(selectedFile);
      setActiveResult(result);
      setPreviewRecords(result.previewRecords || []);
      if (result.status === 'FAILED_SCHEMA') {
        warning(`Schema validation failed for ${result.fileName}`);
      } else {
        success(`Processed ${result.cleaningSummary?.cleanedRows || 0} valid records`, 'ETL Pipeline Complete');
      }
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      fetchHistory();
    } catch (err) {
      error(err.message || 'ETL upload failed');
    } finally {
      setUploading(false);
    }
  };

  const handleInspectRun = async (run) => {
    try {
      setSparkSummary(null);
      const data = await etlService.getDatasetRecords(run.datasetId, 50);
      setActiveResult({
        ...run,
        previewRecords: data.records || [],
      });
      setPreviewRecords(data.records || []);
    } catch (err) {
      error(err.message || 'Failed to load dataset records');
    }
  };

  const handleRunSpark = async () => {
    if (!activeResult?.datasetId) return;
    try {
      setRunningSpark(true);
      const summary = await etlService.runSparkSummary(activeResult.datasetId);
      setSparkSummary(summary);
      success(`Distributed aggregation completed via ${summary.engine}`);
    } catch (err) {
      error(err.message || 'Failed to run distributed aggregation');
    } finally {
      setRunningSpark(false);
    }
  };

  const valReport = activeResult?.validationReport;
  const cleanSummary = activeResult?.cleaningSummary;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Management & ETL"
        description="Ingest, validate, clean, normalize, and inspect agricultural CSV datasets for analytics and machine learning."
        icon={Database}
        actions={
          <div className="flex items-center gap-2">
            <a href={etlService.getTemplateUrl()} target="_blank" rel="noreferrer">
              <Button variant="secondary" icon={Download}>
                Sample CSV Template
              </Button>
            </a>
            <Button variant="secondary" icon={RefreshCw} onClick={fetchHistory}>
              Refresh
            </Button>
          </div>
        }
      />

      {/* Upload & ETL Pipeline Visualization */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Upload Agricultural Dataset</CardTitle>
            <CardDescription>
              Required columns: farm_id, crop_type, quantity, harvest_date, shelf_life_days
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div
              onClick={() => fileInputRef.current?.click()}
              className="border-2 border-dashed border-zinc-800 hover:border-emerald-500/50 rounded-xl p-6 text-center cursor-pointer transition-colors bg-zinc-950/60"
            >
              <Upload className="w-8 h-8 text-emerald-400 mx-auto mb-2" />
              <p className="text-sm font-medium text-white">
                {selectedFile ? selectedFile.name : 'Click to choose a CSV file'}
              </p>
              <p className="text-xs text-zinc-500 mt-1">
                {selectedFile
                  ? `${(selectedFile.size / 1024).toFixed(1)} KB • Ready to process`
                  : 'Max 10 MB • UTF-8 CSV format'}
              </p>
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv"
                onChange={handleFileChange}
                className="hidden"
              />
            </div>

            <Button
              variant="primary"
              className="w-full"
              icon={FileSpreadsheet}
              loading={uploading}
              disabled={!selectedFile || uploading}
              onClick={handleUpload}
            >
              {uploading ? 'Running ETL Pipeline...' : 'Run ETL Pipeline'}
            </Button>
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>ETL Pipeline Architecture</CardTitle>
            <CardDescription>
              Raw datasets are preserved separately from cleaned & normalized MongoDB records
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 pt-2">
              {ETL_STAGES.map((stage, idx) => (
                <React.Fragment key={stage}>
                  <div className="px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-xs font-mono text-zinc-200 flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-emerald-400" />
                    {stage}
                  </div>
                  {idx < ETL_STAGES.length - 1 && (
                    <ArrowRight className="w-4 h-4 text-zinc-600 shrink-0" />
                  )}
                </React.Fragment>
              ))}
            </div>

            {activeResult ? (
              <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-xs text-zinc-500 font-mono">ACTIVE DATASET</p>
                  <p className="text-sm font-semibold text-white">{activeResult.fileName}</p>
                  <p className="text-xs text-zinc-400 font-mono">{activeResult.datasetId}</p>
                </div>
                <div className="flex items-center gap-3">
                  <Badge variant={activeResult.status === 'COMPLETED' ? 'success' : 'warning'}>
                    {activeResult.status}
                  </Badge>
                  {activeResult.status === 'COMPLETED' && (
                    <Button
                      size="sm"
                      variant="secondary"
                      icon={Cpu}
                      loading={runningSpark}
                      onClick={handleRunSpark}
                    >
                      Run PySpark Summary
                    </Button>
                  )}
                </div>
              </div>
            ) : (
              <div className="p-4 rounded-xl bg-zinc-950/60 border border-zinc-900 text-xs text-zinc-500">
                Upload a CSV file or select a past execution from the history table below to inspect data quality metrics and cleaned records.
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Data Quality Cards */}
      {activeResult && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
          <Card className="p-4">
            <p className="text-[11px] font-mono text-zinc-500 uppercase">Quality Score</p>
            <p className="text-2xl font-bold text-emerald-400 mt-1">{activeResult.qualityScore}%</p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-mono text-zinc-500 uppercase">Total Rows</p>
            <p className="text-2xl font-bold text-white mt-1">{valReport?.totalRows ?? 0}</p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-mono text-zinc-500 uppercase">Cleaned Rows</p>
            <p className="text-2xl font-bold text-emerald-400 mt-1">{cleanSummary?.cleanedRows ?? 0}</p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-mono text-zinc-500 uppercase">Missing Values</p>
            <p className="text-2xl font-bold text-amber-400 mt-1">
              {Object.values(valReport?.missingValueStats || {}).reduce((a, b) => a + b, 0)}
            </p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-mono text-zinc-500 uppercase">Duplicates Removed</p>
            <p className="text-2xl font-bold text-blue-400 mt-1">{cleanSummary?.duplicatesRemoved ?? 0}</p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-mono text-zinc-500 uppercase">Invalid Rows</p>
            <p className="text-2xl font-bold text-red-400 mt-1">{valReport?.invalidRowCount ?? 0}</p>
          </Card>
        </div>
      )}

      {/* PySpark Distributed Summary */}
      {sparkSummary && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Layers className="w-4 h-4 text-emerald-400" />
              Distributed Aggregation Summary ({sparkSummary.engine})
            </CardTitle>
            <CardDescription>
              {sparkSummary.note || `Processed across ${sparkSummary.partitions} partitions`}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Crop Type</TableHead>
                  <TableHead>Records</TableHead>
                  <TableHead>Total Quantity (kg)</TableHead>
                  <TableHead>Avg Shelf Life (days)</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(sparkSummary.cropSummary || []).map((row) => (
                  <TableRow key={row.crop_type}>
                    <TableCell className="font-medium text-white">{row.crop_type}</TableCell>
                    <TableCell>{row.record_count}</TableCell>
                    <TableCell className="font-mono text-emerald-400">{row.total_quantity}</TableCell>
                    <TableCell className="font-mono">{row.avg_shelf_life_days}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {/* Validation & Error Report */}
      {valReport && valReport.failedRows && valReport.failedRows.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-amber-400">
              <AlertTriangle className="w-4 h-4" />
              Validation & Rejected Rows Report
            </CardTitle>
            <CardDescription>Rows excluded during cleaning with documented failure reasons</CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Row #</TableHead>
                  <TableHead>Farm ID</TableHead>
                  <TableHead>Failure Reasons</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {valReport.failedRows.slice(0, 20).map((f, idx) => (
                  <TableRow key={idx}>
                    <TableCell className="font-mono">{f.rowIndex}</TableCell>
                    <TableCell className="font-mono">{f.farm_id || '—'}</TableCell>
                    <TableCell className="text-red-400 text-xs">
                      {Array.isArray(f.reasons) ? f.reasons.join('; ') : f.reason}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {/* Cleaned Records Preview */}
      {previewRecords.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Cleaned & Transformed Records Preview</CardTitle>
            <CardDescription>Showing up to 25 normalized records with derived features</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Farm ID</TableHead>
                    <TableHead>Crop</TableHead>
                    <TableHead>Qty (kg)</TableHead>
                    <TableHead>Harvest Date</TableHead>
                    <TableHead>Shelf Life (d)</TableHead>
                    <TableHead>Age (d)</TableHead>
                    <TableHead>Storage</TableHead>
                    <TableHead>Norm Qty</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {previewRecords.slice(0, 25).map((rec, idx) => (
                    <TableRow key={idx}>
                      <TableCell className="font-mono">{rec.farm_id}</TableCell>
                      <TableCell className="font-medium text-white">{rec.crop_type}</TableCell>
                      <TableCell className="font-mono">{rec.quantity}</TableCell>
                      <TableCell className="font-mono text-xs">{rec.harvest_date}</TableCell>
                      <TableCell className="font-mono">{rec.shelf_life_days}</TableCell>
                      <TableCell className="font-mono">{rec.harvest_age_days}</TableCell>
                      <TableCell>
                        <Badge variant="neutral">{rec.storage_condition || 'AMBIENT'}</Badge>
                      </TableCell>
                      <TableCell className="font-mono text-emerald-400">{rec.quantity_normalized}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* ETL Execution History */}
      <Card>
        <CardHeader>
          <CardTitle>ETL Execution History</CardTitle>
          <CardDescription>Persisted dataset ingestion runs and quality scores</CardDescription>
        </CardHeader>
        <CardContent>
          {loadingHistory ? (
            <TableSkeleton rows={4} />
          ) : history.length === 0 ? (
            <EmptyState
              icon={Database}
              title="No ETL runs yet"
              description="Upload your first agricultural CSV dataset above to run the pipeline."
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Dataset ID</TableHead>
                  <TableHead>File Name</TableHead>
                  <TableHead>Uploaded</TableHead>
                  <TableHead>Rows (Valid / Total)</TableHead>
                  <TableHead>Quality Score</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Inspect</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {history.map((run) => (
                  <TableRow key={run.datasetId}>
                    <TableCell className="font-mono text-xs">{run.datasetId}</TableCell>
                    <TableCell className="font-medium text-white">{run.fileName}</TableCell>
                    <TableCell className="text-xs text-zinc-400">{formatDate(run.uploadedAt)}</TableCell>
                    <TableCell className="font-mono">
                      {run.validRows} / {run.totalRows}
                    </TableCell>
                    <TableCell className="font-mono text-emerald-400">{run.qualityScore}%</TableCell>
                    <TableCell>
                      <Badge variant={run.status === 'COMPLETED' ? 'success' : 'warning'}>
                        {run.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        size="sm"
                        variant="ghost"
                        icon={Eye}
                        onClick={() => handleInspectRun(run)}
                      >
                        Inspect
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default DataManagement;
