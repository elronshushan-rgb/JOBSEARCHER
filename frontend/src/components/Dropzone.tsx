import { useDropzone, type FileRejection } from 'react-dropzone';
import { t } from '../i18n';
import { MAX_UPLOAD_BYTES, MAX_UPLOAD_MB } from '../config';

const ACCEPT = {
  'application/pdf': ['.pdf'],
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
};

interface Props {
  disabled?: boolean;
  onFile: (file: File) => void;
  onReject: (message: string) => void;
}

function rejectionMessage(rejections: FileRejection[]): string {
  if (rejections.length > 1) return t('upload.errorTooMany');
  const code = rejections[0]?.errors[0]?.code;
  if (code === 'file-too-large') return t('upload.errorTooLarge', { maxMb: MAX_UPLOAD_MB });
  if (code === 'too-many-files') return t('upload.errorTooMany');
  return t('upload.errorBadType');
}

export default function Dropzone({ disabled, onFile, onReject }: Props) {
  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    accept: ACCEPT,
    maxSize: MAX_UPLOAD_BYTES,
    multiple: false,
    disabled,
    noClick: true,
    onDrop: (accepted, rejected) => {
      if (rejected.length > 0) onReject(rejectionMessage(rejected));
      else if (accepted[0]) onFile(accepted[0]);
    },
  });

  return (
    <div
      {...getRootProps({
        className: `dropzone${isDragActive ? ' dropzone--active' : ''}${disabled ? ' dropzone--disabled' : ''}`,
      })}
    >
      <input {...getInputProps({ 'aria-label': t('upload.chooseFile') })} data-testid="resume-input" />
      <svg className="dropzone__icon" viewBox="0 0 24 24" aria-hidden="true">
        <path
          d="M12 16V4m0 0-4 4m4-4 4 4M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <p className="dropzone__title">{isDragActive ? t('upload.dropActive') : t('upload.dropHere')}</p>
      <p className="muted">{t('upload.or')}</p>
      <button type="button" className="btn btn--primary" onClick={open} disabled={disabled}>
        {t('upload.chooseFile')}
      </button>
      <p className="muted dropzone__hint">{t('upload.hint', { maxMb: MAX_UPLOAD_MB })}</p>
    </div>
  );
}
