import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { t } from '../i18n';
import { api, ApiError } from '../api/client';
import ConfirmDialog from './ConfirmDialog';
import Alert from './Alert';

export default function DeleteAllButton() {
  const [open, setOpen] = useState(false);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const del = useMutation({
    mutationFn: api.deleteAllData,
    onSuccess: () => {
      setOpen(false);
      qc.clear();
      navigate('/upload', { state: { deleted: true } });
    },
  });

  return (
    <>
      <button type="button" className="btn btn--small btn--danger-outline" onClick={() => setOpen(true)}>
        {t('data.deleteAll')}
      </button>
      {open && (
        <ConfirmDialog
          title={t('data.confirmTitle')}
          body={
            <>
              <p>{t('data.confirmBody')}</p>
              {del.isError && (
                <Alert kind="error">{del.error instanceof ApiError ? del.error.message : t('errors.unknown')}</Alert>
              )}
            </>
          }
          confirmLabel={del.isPending ? t('data.deleting') : t('data.confirm')}
          cancelLabel={t('data.cancel')}
          busy={del.isPending}
          danger
          onConfirm={() => del.mutate()}
          onCancel={() => {
            del.reset();
            setOpen(false);
          }}
        />
      )}
    </>
  );
}
