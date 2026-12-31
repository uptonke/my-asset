select cron.schedule('aos-evidence-close-v1','15,45 8-16 * * *','select aos_close.check_evidence()');
