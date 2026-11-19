"""
Service for exporting evaluation reports to PDF and CSV formats
"""
import io
import csv
from datetime import datetime
from typing import Dict, Any
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.enums import TA_CENTER, TA_LEFT
import logging

logger = logging.getLogger(__name__)


class ExportService:
    """Service for generating report exports"""
    
    @staticmethod
    def generate_csv(report_data: Dict[str, Any]) -> io.BytesIO:
        """
        Generate CSV export of evaluation report
        
        Args:
            report_data: Complete report data from database
            
        Returns:
            BytesIO buffer containing CSV data
        """
        try:
            output = io.StringIO()
            writer = csv.writer(output)
            
            # Header information
            writer.writerow(['RAG Evaluation Report - CSV Export'])
            writer.writerow([])
            writer.writerow(['Report Name', report_data.get('report_name', 'N/A')])
            writer.writerow(['Created At', report_data.get('created_at', 'N/A')])
            writer.writerow(['Tags', ', '.join(report_data.get('tags', []))])
            writer.writerow(['Notes', report_data.get('notes', '')])
            writer.writerow([])
            
            # Original inputs
            writer.writerow(['=== ORIGINAL INPUTS ==='])
            writer.writerow(['Query', report_data.get('query', 'N/A')])
            writer.writerow(['LLM Output', report_data.get('llm_output', 'N/A')])
            writer.writerow([])
            writer.writerow(['Context'])
            writer.writerow([report_data.get('context', 'N/A')])
            writer.writerow([])
            
            # Aggregate metrics
            writer.writerow(['=== AGGREGATE METRICS ==='])
            metrics = report_data.get('aggregate_metrics', {})
            writer.writerow(['Metric', 'Value'])

            # Dynamic category rates (custom rubrics) or default metrics
            category_rates = metrics.get('category_rates')
            if category_rates:
                for name, rate in category_rates.items():
                    writer.writerow([name.replace('_', ' ').title() + ' Rate', f"{rate * 100:.2f}%"])
            else:
                writer.writerow(['Faithfulness Rate', f"{metrics.get('faithfulness_rate', 0) * 100:.2f}%"])
                writer.writerow(['Hallucination Rate', f"{metrics.get('hallucination_rate', 0) * 100:.2f}%"])
                writer.writerow(['Inferred Rate', f"{metrics.get('inferred_rate', 0) * 100:.2f}%"])
                writer.writerow(['Extrapolated Rate', f"{metrics.get('extrapolated_rate', 0) * 100:.2f}%"])

            writer.writerow(['Precision', f"{metrics.get('precision', 0) * 100:.2f}%"])
            writer.writerow(['Recall', f"{metrics.get('recall', 0) * 100:.2f}%"])
            writer.writerow(['F1 Score', f"{metrics.get('f1_score', 0) * 100:.2f}%"])
            writer.writerow(['Total Sentences', metrics.get('total_sentences', 0)])
            writer.writerow([])
            
            # Retrieval-specific metrics (if this is a retrieval evaluation report)
            if 'recall_at_k' in metrics:
                writer.writerow(['=== RETRIEVAL METRICS ==='])
                writer.writerow(['Metric', 'Value'])
                writer.writerow(['Recall@K', f"{metrics.get('recall_at_k', 0) * 100:.2f}%"])
                writer.writerow(['Precision@K', f"{metrics.get('precision_at_k', 0) * 100:.2f}%"])
                writer.writerow(['K', metrics.get('k', 'N/A')])
                writer.writerow(['Relevant Chunks Found', metrics.get('relevant_chunks_found', 0)])
                writer.writerow(['Total Ground Truth Chunks', metrics.get('total_ground_truth_chunks', 0)])
                writer.writerow(['Total Retrieved Chunks', metrics.get('total_retrieved_chunks', 0)])
                writer.writerow([])

                # Noise metrics
                noise_metrics = metrics.get('noise_metrics', {})
                if noise_metrics:
                    writer.writerow(['=== NOISE METRICS ==='])
                    writer.writerow(['Metric', 'Value'])
                    writer.writerow(['Noise Rate', f"{noise_metrics.get('noise_rate', 0) * 100:.2f}%"])
                    writer.writerow(['Signal-to-Noise Ratio', noise_metrics.get('signal_to_noise_ratio', 'N/A')])
                    writer.writerow(['Total Noise Chunks', noise_metrics.get('total_noise_chunks', 0)])
                    writer.writerow(['Total Signal Chunks', noise_metrics.get('total_signal_chunks', 0)])
                    writer.writerow([])

                    distribution = noise_metrics.get('noise_distribution', {})
                    if distribution:
                        writer.writerow(['=== NOISE DISTRIBUTION ==='])
                        writer.writerow(['Noise Type', 'Count', 'Percentage'])
                        dist_pct = noise_metrics.get('noise_distribution_pct', {})
                        for noise_type, count in distribution.items():
                            writer.writerow([noise_type, count, f"{dist_pct.get(noise_type, 0)}%"])
                        writer.writerow([])

            # Cost estimate
            cost_est = report_data.get('cost_estimate', {})
            if cost_est:
                writer.writerow(['=== LLM COST ESTIMATE ==='])
                writer.writerow(['Metric', 'Value'])
                writer.writerow(['Total Tokens', cost_est.get('total_tokens', 0)])
                writer.writerow(['Input Tokens', cost_est.get('total_input_tokens', 0)])
                writer.writerow(['Output Tokens', cost_est.get('total_output_tokens', 0)])
                writer.writerow(['Estimated Cost (USD)', f"${cost_est.get('total_estimated_cost_usd', 0):.4f}"])
                writer.writerow([])
                llm_calls = cost_est.get('llm_calls', [])
                if llm_calls:
                    writer.writerow(['Purpose', 'Model', 'Provider', 'Input Tokens', 'Output Tokens', 'Cost (USD)'])
                    for call in llm_calls:
                        writer.writerow([
                            call.get('purpose', ''),
                            call.get('model', ''),
                            call.get('provider', ''),
                            call.get('input_tokens', 0),
                            call.get('output_tokens', 0),
                            f"${call.get('estimated_cost_usd', 0):.4f}"
                        ])
                    writer.writerow([])

            # Sentence-level evaluations (generation reports) / Chunk analysis (retrieval reports)
            sentence_evals = report_data.get('sentence_evaluations', [])
            if sentence_evals and sentence_evals[0].get('classification'):
                # Generation report: sentence evaluations
                writer.writerow(['=== SENTENCE EVALUATIONS ==='])
                writer.writerow(['#', 'Sentence', 'Classification', 'Justification', 'Supporting Evidence'])
                for eval_item in sentence_evals:
                    writer.writerow([
                        eval_item.get('sentence_number', ''),
                        eval_item.get('sentence_text', ''),
                        eval_item.get('classification', ''),
                        eval_item.get('justification', ''),
                        eval_item.get('supporting_chunk', 'N/A')
                    ])
            elif sentence_evals and sentence_evals[0].get('chunk_number') is not None:
                # Retrieval report: chunk analysis
                writer.writerow(['=== CHUNK ANALYSIS ==='])
                writer.writerow(['#', 'Chunk Text', 'Status', 'Noise Type', 'Noise Justification'])
                for eval_item in sentence_evals:
                    writer.writerow([
                        eval_item.get('chunk_number', ''),
                        eval_item.get('chunk_text', ''),
                        eval_item.get('status', ''),
                        eval_item.get('noise_type', '') or '',
                        eval_item.get('noise_justification', '') or ''
                    ])
            else:
                writer.writerow(['=== SENTENCE EVALUATIONS ==='])
                writer.writerow(['#', 'Sentence', 'Classification', 'Justification', 'Supporting Evidence'])
                for eval_item in sentence_evals:
                    writer.writerow([
                        eval_item.get('sentence_number', ''),
                        eval_item.get('sentence_text', ''),
                        eval_item.get('classification', ''),
                        eval_item.get('justification', ''),
                        eval_item.get('supporting_chunk', 'N/A')
                    ])
            
            # A/B Comparison data (if this is a comparison report)
            comparison_data = report_data.get('comparison_data')
            if comparison_data:
                writer.writerow(['=== A/B COMPARISON ==='])
                delta_summary = comparison_data.get('delta_summary', [])
                if delta_summary:
                    writer.writerow(['Metric', 'Config A', 'Config B', 'Delta', 'Winner'])
                    for entry in delta_summary:
                        writer.writerow([
                            entry.get('metric', ''),
                            entry.get('config_a_value', ''),
                            entry.get('config_b_value', ''),
                            entry.get('delta', ''),
                            entry.get('winner', ''),
                        ])
                    writer.writerow([])

                for config_key, config_label in [('config_a_result', 'Config A'), ('config_b_result', 'Config B')]:
                    config_result = comparison_data.get(config_key, {})
                    config_info = config_result.get('config', {})
                    writer.writerow([f'=== {config_label}: {config_info.get("label", config_key)} ==='])
                    writer.writerow(['RAG Source', config_info.get('rag_source', '')])
                    writer.writerow(['Top K', config_info.get('top_k', '')])
                    writer.writerow(['Alpha', config_info.get('alpha', '')])
                    ret_metrics = config_result.get('retrieval_metrics', {})
                    if ret_metrics:
                        writer.writerow(['Recall@K', f"{ret_metrics.get('recall_at_k', 0) * 100:.2f}%"])
                        writer.writerow(['Precision@K', f"{ret_metrics.get('precision_at_k', 0) * 100:.2f}%"])
                    gen_metrics = config_result.get('generation_metrics', {})
                    if gen_metrics:
                        writer.writerow(['Faithfulness Rate', f"{gen_metrics.get('faithfulness_rate', 0) * 100:.2f}%"])
                        writer.writerow(['F1 Score', f"{gen_metrics.get('f1_score', 0) * 100:.2f}%"])
                    writer.writerow([])

            # Annotation data (if annotations were saved with the report)
            annotations = report_data.get('annotations', [])
            if annotations:
                writer.writerow(['=== CHUNK ANNOTATIONS ==='])
                writer.writerow(['Chunk #', 'Chunk Text', 'Relevance', 'Notes'])
                for ann in annotations:
                    writer.writerow([
                        ann.get('chunk_number', ''),
                        ann.get('chunk_text', ''),
                        ann.get('relevance', ''),
                        ann.get('notes', ''),
                    ])
                writer.writerow([])

            # Convert StringIO to BytesIO
            csv_bytes = io.BytesIO()
            csv_bytes.write(output.getvalue().encode('utf-8-sig'))  # UTF-8 with BOM for Excel compatibility
            csv_bytes.seek(0)
            
            logger.info(f"CSV export generated successfully for report {report_data.get('_id')}")
            return csv_bytes
            
        except Exception as e:
            logger.error(f"Failed to generate CSV: {e}")
            raise
    
    @staticmethod
    def generate_pdf(report_data: Dict[str, Any]) -> io.BytesIO:
        """
        Generate PDF export of evaluation report
        
        Args:
            report_data: Complete report data from database
            
        Returns:
            BytesIO buffer containing PDF data
        """
        try:
            buffer = io.BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=letter, 
                                  rightMargin=0.75*inch, leftMargin=0.75*inch,
                                  topMargin=1*inch, bottomMargin=1*inch)
            
            # Container for PDF elements
            elements = []
            
            # Styles
            styles = getSampleStyleSheet()
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=24,
                textColor=colors.HexColor('#667eea'),
                spaceAfter=30,
                alignment=TA_CENTER
            )
            heading_style = ParagraphStyle(
                'CustomHeading',
                parent=styles['Heading2'],
                fontSize=16,
                textColor=colors.HexColor('#333333'),
                spaceAfter=12,
                spaceBefore=12
            )
            normal_style = styles['Normal']
            
            # Title
            elements.append(Paragraph("RAG Evaluation Report", title_style))
            elements.append(Spacer(1, 0.2*inch))
            
            # Style for table cells
            cell_style = ParagraphStyle(
                'CellText',
                parent=styles['Normal'],
                fontSize=10,
                leading=14,
                wordWrap='CJK'
            )
            
            # Report metadata
            metadata_data = [
                [Paragraph('<b>Report Name:</b>', cell_style), 
                 Paragraph(report_data.get('report_name', 'N/A'), cell_style)],
                [Paragraph('<b>Created:</b>', cell_style), 
                 Paragraph(str(report_data.get('created_at', 'N/A')), cell_style)],
                [Paragraph('<b>Tags:</b>', cell_style), 
                 Paragraph(', '.join(report_data.get('tags', [])) or 'None', cell_style)],
            ]
            
            if report_data.get('notes'):
                metadata_data.append([
                    Paragraph('<b>Notes:</b>', cell_style), 
                    Paragraph(report_data.get('notes', ''), cell_style)
                ])
            
            metadata_table = Table(metadata_data, colWidths=[1.5*inch, 5*inch])
            metadata_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f0f0f0')),
                ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
                ('ALIGN', (0, 0), (0, -1), 'RIGHT'),
                ('ALIGN', (1, 0), (1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                ('PADDING', (0, 0), (-1, -1), 8),
            ]))
            elements.append(metadata_table)
            elements.append(Spacer(1, 0.3*inch))
            
            # Aggregate Metrics
            elements.append(Paragraph("Summary Metrics", heading_style))
            
            metrics = report_data.get('aggregate_metrics', {})
            metrics_data = [['Metric', 'Value']]

            # Dynamic category rates (custom rubrics) or default metrics
            category_rates = metrics.get('category_rates')
            if category_rates:
                for name, rate in category_rates.items():
                    metrics_data.append([name.replace('_', ' ').title() + ' Rate', f"{rate * 100:.2f}%"])
            else:
                metrics_data.extend([
                    ['Faithfulness Rate', f"{metrics.get('faithfulness_rate', 0) * 100:.2f}%"],
                    ['Hallucination Rate', f"{metrics.get('hallucination_rate', 0) * 100:.2f}%"],
                    ['Inferred Rate', f"{metrics.get('inferred_rate', 0) * 100:.2f}%"],
                    ['Extrapolated Rate', f"{metrics.get('extrapolated_rate', 0) * 100:.2f}%"],
                ])

            metrics_data.extend([
                ['Precision', f"{metrics.get('precision', 0) * 100:.2f}%"],
                ['Recall', f"{metrics.get('recall', 0) * 100:.2f}%"],
                ['F1 Score', f"{metrics.get('f1_score', 0) * 100:.2f}%"],
                ['Total Sentences', str(metrics.get('total_sentences', 0))],
            ])
            
            metrics_table = Table(metrics_data, colWidths=[3*inch, 3.5*inch])
            metrics_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('PADDING', (0, 0), (-1, -1), 8),
            ]))
            elements.append(metrics_table)
            elements.append(Spacer(1, 0.3*inch))
            
            # Retrieval + Noise metrics (if this is a retrieval evaluation report)
            if 'recall_at_k' in metrics:
                elements.append(Paragraph("Retrieval Metrics", heading_style))
                retrieval_data = [
                    ['Metric', 'Value'],
                    ['Recall@K', f"{metrics.get('recall_at_k', 0) * 100:.2f}%"],
                    ['Precision@K', f"{metrics.get('precision_at_k', 0) * 100:.2f}%"],
                    ['K', str(metrics.get('k', 'N/A'))],
                    ['Relevant Chunks Found', str(metrics.get('relevant_chunks_found', 0))],
                    ['Total Ground Truth', str(metrics.get('total_ground_truth_chunks', 0))],
                    ['Total Retrieved', str(metrics.get('total_retrieved_chunks', 0))],
                ]
                noise_metrics = metrics.get('noise_metrics', {})
                if noise_metrics:
                    retrieval_data.extend([
                        ['Noise Rate', f"{noise_metrics.get('noise_rate', 0) * 100:.2f}%"],
                        ['Signal-to-Noise Ratio', str(noise_metrics.get('signal_to_noise_ratio', 'N/A'))],
                        ['Noise Chunks', str(noise_metrics.get('total_noise_chunks', 0))],
                        ['Signal Chunks', str(noise_metrics.get('total_signal_chunks', 0))],
                    ])

                ret_table = Table(retrieval_data, colWidths=[3*inch, 3.5*inch])
                ret_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 12),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('PADDING', (0, 0), (-1, -1), 8),
                ]))
                elements.append(ret_table)
                elements.append(Spacer(1, 0.2*inch))

                # Noise type distribution table
                distribution = noise_metrics.get('noise_distribution', {}) if noise_metrics else {}
                if distribution:
                    elements.append(Paragraph("Noise Type Distribution", heading_style))
                    dist_pct = noise_metrics.get('noise_distribution_pct', {})
                    noise_dist_data = [['Noise Type', 'Count', 'Percentage']]
                    for noise_type, count in distribution.items():
                        noise_dist_data.append([
                            noise_type.replace('_', ' ').title(),
                            str(count),
                            f"{dist_pct.get(noise_type, 0)}%"
                        ])

                    NOISE_TYPE_COLORS = {
                        'off_topic': colors.HexColor('#f8d7da'),
                        'tangentially_related': colors.HexColor('#fff3cd'),
                        'redundant': colors.HexColor('#e8daef'),
                        'outdated': colors.HexColor('#d5dbdb'),
                        'too_generic': colors.HexColor('#d4e6f1'),
                        'wrong_entity': colors.HexColor('#fdebd0'),
                    }

                    dist_table = Table(noise_dist_data, colWidths=[2.5*inch, 2*inch, 2*inch])
                    style_cmds = [
                        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
                        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                        ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                        ('PADDING', (0, 0), (-1, -1), 6),
                        ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
                    ]
                    for row_idx, (noise_type, _) in enumerate(distribution.items(), 1):
                        bg = NOISE_TYPE_COLORS.get(noise_type, colors.beige)
                        style_cmds.append(('BACKGROUND', (0, row_idx), (-1, row_idx), bg))
                    dist_table.setStyle(TableStyle(style_cmds))
                    elements.append(dist_table)
                    elements.append(Spacer(1, 0.3*inch))

            # Cost estimate
            cost_est = report_data.get('cost_estimate', {})
            if cost_est:
                elements.append(Paragraph("LLM Cost Estimate", heading_style))
                cost_data = [
                    ['Metric', 'Value'],
                    ['Total Tokens', str(cost_est.get('total_tokens', 0))],
                    ['Input Tokens', str(cost_est.get('total_input_tokens', 0))],
                    ['Output Tokens', str(cost_est.get('total_output_tokens', 0))],
                    ['Estimated Cost (USD)', f"${cost_est.get('total_estimated_cost_usd', 0):.4f}"],
                ]
                cost_table = Table(cost_data, colWidths=[3*inch, 3.5*inch])
                cost_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#27ae60')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 12),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#eafaf1')),
                    ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                    ('PADDING', (0, 0), (-1, -1), 8),
                ]))
                elements.append(cost_table)

                llm_calls = cost_est.get('llm_calls', [])
                if llm_calls:
                    elements.append(Spacer(1, 0.1*inch))
                    call_data = [['Purpose', 'Model', 'Input', 'Output', 'Cost']]
                    for call in llm_calls:
                        call_data.append([
                            call.get('purpose', '').replace('_', ' '),
                            call.get('model', ''),
                            str(call.get('input_tokens', 0)),
                            str(call.get('output_tokens', 0)),
                            f"${call.get('estimated_cost_usd', 0):.4f}"
                        ])
                    call_table = Table(call_data, colWidths=[1.8*inch, 1.5*inch, 1*inch, 1*inch, 1.2*inch])
                    call_table.setStyle(TableStyle([
                        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#27ae60')),
                        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                        ('FONTSIZE', (0, 0), (-1, -1), 9),
                        ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                        ('PADDING', (0, 0), (-1, -1), 5),
                        ('ALIGN', (2, 0), (-1, -1), 'CENTER'),
                    ]))
                    elements.append(call_table)

                elements.append(Spacer(1, 0.3*inch))

            # A/B Comparison data (if comparison report)
            comparison_data = report_data.get('comparison_data')
            if comparison_data:
                elements.append(Paragraph("A/B Comparison Results", heading_style))

                delta_summary = comparison_data.get('delta_summary', [])
                if delta_summary:
                    delta_data = [['Metric', 'Config A', 'Config B', 'Delta', 'Winner']]
                    for entry in delta_summary:
                        a_val = entry.get('config_a_value')
                        b_val = entry.get('config_b_value')
                        delta = entry.get('delta')
                        delta_data.append([
                            entry.get('metric', ''),
                            f"{a_val:.4f}" if a_val is not None else '—',
                            f"{b_val:.4f}" if b_val is not None else '—',
                            f"{delta:+.4f}" if delta is not None else '—',
                            entry.get('winner', '').replace('_', ' '),
                        ])

                    delta_table = Table(delta_data, colWidths=[1.6*inch, 1.2*inch, 1.2*inch, 1*inch, 1.5*inch])
                    delta_table.setStyle(TableStyle([
                        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e67e22')),
                        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                        ('FONTSIZE', (0, 0), (-1, 0), 10),
                        ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                        ('PADDING', (0, 0), (-1, -1), 6),
                        ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
                        ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#fef5e7')),
                    ]))
                    elements.append(delta_table)
                    elements.append(Spacer(1, 0.3*inch))

            # Annotations (if saved with the report)
            annotations = report_data.get('annotations', [])
            if annotations:
                elements.append(Paragraph("Chunk Annotations", heading_style))
                ann_data = [['Chunk #', 'Relevance', 'Notes']]
                for ann in annotations:
                    ann_data.append([
                        str(ann.get('chunk_number', '')),
                        ann.get('relevance', '').replace('_', ' '),
                        ann.get('notes', '') or '',
                    ])
                ann_table = Table(ann_data, colWidths=[1*inch, 2*inch, 3.5*inch])
                ann_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#5568d3')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                    ('PADDING', (0, 0), (-1, -1), 6),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f0f3ff')),
                ]))
                elements.append(ann_table)
                elements.append(Spacer(1, 0.3*inch))

            # Original Inputs
            elements.append(Paragraph("Original Inputs", heading_style))
            
            # Create wrapped paragraphs for long text
            query_text = report_data.get('query', 'N/A')
            llm_output_text = report_data.get('llm_output', 'N/A')
            
            elements.append(Paragraph("<b>Query:</b>", normal_style))
            elements.append(Paragraph(query_text, normal_style))
            elements.append(Spacer(1, 0.1*inch))
            
            elements.append(Paragraph("<b>LLM Output:</b>", normal_style))
            elements.append(Paragraph(llm_output_text, normal_style))
            elements.append(Spacer(1, 0.3*inch))
            
            # Page break before sentence evaluations
            elements.append(PageBreak())
            
            # Sentence Evaluations
            elements.append(Paragraph("Detailed Sentence Analysis", heading_style))
            
            # Use the same cell_style defined earlier for consistency
            sentence_evals = report_data.get('sentence_evaluations', [])
            for idx, eval_item in enumerate(sentence_evals, 1):
                # Color code based on classification
                classification = eval_item.get('classification', '').lower()
                if classification == 'faithful':
                    bg_color = colors.HexColor('#d4edda')
                elif classification == 'hallucination':
                    bg_color = colors.HexColor('#f8d7da')
                elif classification == 'inferred':
                    bg_color = colors.HexColor('#fff3cd')
                else:  # extrapolated
                    bg_color = colors.HexColor('#d1ecf1')
                
                # Use Paragraph objects for text wrapping
                eval_data = [
                    [Paragraph(f"<b>Sentence #{eval_item.get('sentence_number', idx)}</b>", cell_style), 
                     Paragraph(f"<b>Classification: {eval_item.get('classification', 'N/A').upper()}</b>", cell_style)],
                    [Paragraph('<b>Sentence:</b>', cell_style), 
                     Paragraph(eval_item.get('sentence_text', 'N/A'), cell_style)],
                    [Paragraph('<b>Justification:</b>', cell_style), 
                     Paragraph(eval_item.get('justification', 'N/A'), cell_style)],
                ]
                
                if eval_item.get('supporting_chunk') and eval_item.get('supporting_chunk') != 'N/A':
                    eval_data.append([
                        Paragraph('<b>Supporting Evidence:</b>', cell_style), 
                        Paragraph(eval_item.get('supporting_chunk', ''), cell_style)
                    ])
                
                eval_table = Table(eval_data, colWidths=[1.5*inch, 5*inch])
                eval_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), bg_color),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('ALIGN', (0, 0), (0, -1), 'RIGHT'),
                    ('ALIGN', (1, 0), (1, -1), 'LEFT'),
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                    ('PADDING', (0, 0), (-1, -1), 6),
                ]))
                elements.append(eval_table)
                elements.append(Spacer(1, 0.15*inch))
            
            # Build PDF
            doc.build(elements)
            buffer.seek(0)
            
            logger.info(f"PDF export generated successfully for report {report_data.get('_id')}")
            return buffer
            
        except Exception as e:
            logger.error(f"Failed to generate PDF: {e}")
            raise


# Global service instance
export_service = ExportService()
