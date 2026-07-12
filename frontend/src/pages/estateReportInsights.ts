import type { EstateDashboard } from '../types';

export type EstateInsightTone = 'progress' | 'attention' | 'risk' | 'neutral';

export interface EstateReportPriority {
  title: string;
  detail: string;
  tone: EstateInsightTone;
}

export interface EstateReportInsights {
  totalFiles: number;
  completionRate: number;
  verificationRate: number;
  riskIndicators: number;
  summaryLines: string[];
  priorities: EstateReportPriority[];
}

function percent(value: number, total: number) {
  if (!total) return 0;
  return Math.round((value / total) * 100);
}

function plural(count: number, singular: string, pluralLabel = `${singular}s`) {
  return `${count.toLocaleString()} ${count === 1 ? singular : pluralLabel}`;
}

function beVerb(count: number) {
  return count === 1 ? 'is' : 'are';
}

function haveVerb(count: number) {
  return count === 1 ? 'has' : 'have';
}

export function buildEstateReportInsights(dashboard: EstateDashboard): EstateReportInsights {
  const cards = dashboard.cards;
  const totalFiles = cards.total_files_registered;
  const completionRate = percent(cards.files_completed, totalFiles);
  const verificationRate = percent(cards.files_verified, totalFiles);
  const correctionRate = dashboard.supervisor_metrics.correction_rate;
  const riskIndicators =
    cards.files_requiring_correction +
    cards.files_with_missing_key_metadata +
    cards.files_with_poor_scan_quality +
    cards.files_with_duplicate_file_number_warnings;

  const summaryLines = [
    `${completionRate}% of registered estate files are complete, with ${verificationRate}% verified for business acceptance.`,
    `${plural(cards.files_currently_being_captured, 'file')} ${beVerb(cards.files_currently_being_captured)} still in capture and ${plural(cards.files_awaiting_quality_check, 'file')} ${beVerb(cards.files_awaiting_quality_check)} awaiting quality control.`,
    `${plural(riskIndicators, 'risk indicator')} ${riskIndicators === 1 ? 'requires' : 'require'} management attention across corrections, missing metadata, scan quality, and duplicate warnings.`,
    `Average throughput is ${dashboard.supervisor_metrics.average_files_captured_per_day} files captured per day with a ${correctionRate}% correction rate.`,
  ];

  const priorityCandidates: EstateReportPriority[] = [
    {
      title: 'Resolve metadata gaps',
      detail: `${plural(cards.files_with_missing_key_metadata, 'file')} ${haveVerb(cards.files_with_missing_key_metadata)} missing key metadata that can block search, verification, and audit readiness.`,
      tone: cards.files_with_missing_key_metadata > 0 ? 'risk' : 'progress',
    },
    {
      title: 'Clear correction queue',
      detail: `${plural(cards.files_requiring_correction, 'file')} ${cards.files_requiring_correction === 1 ? 'needs' : 'need'} correction before ${cards.files_requiring_correction === 1 ? 'it can' : 'they can'} progress to verified or completed status.`,
      tone: cards.files_requiring_correction > 0 ? 'attention' : 'progress',
    },
    {
      title: 'Review scan quality exceptions',
      detail: `${plural(cards.files_with_poor_scan_quality, 'file')} ${haveVerb(cards.files_with_poor_scan_quality)} poor scan quality and may require rescanning before archive acceptance.`,
      tone: cards.files_with_poor_scan_quality > 0 ? 'risk' : 'progress',
    },
    {
      title: 'Validate duplicate warnings',
      detail: `${plural(cards.files_with_duplicate_file_number_warnings, 'file')} ${cards.files_with_duplicate_file_number_warnings === 1 ? 'shows' : 'show'} duplicate file number warnings requiring registry confirmation.`,
      tone: cards.files_with_duplicate_file_number_warnings > 0 ? 'attention' : 'progress',
    },
    {
      title: 'Reduce overdue verification',
      detail: `${plural(dashboard.supervisor_metrics.verification_overdue, 'file')} ${beVerb(dashboard.supervisor_metrics.verification_overdue)} overdue for verification.`,
      tone: dashboard.supervisor_metrics.verification_overdue > 0 ? 'attention' : 'progress',
    },
  ];

  const priorities = priorityCandidates
    .filter((item) => !item.detail.startsWith('0 '))
    .slice(0, 3);

  if (!priorities.length) {
    priorities.push({
      title: 'Maintain production cadence',
      detail: 'No priority exceptions are currently visible in the executive dashboard.',
      tone: 'progress',
    });
  }

  return {
    totalFiles,
    completionRate,
    verificationRate,
    riskIndicators,
    summaryLines,
    priorities,
  };
}
