from apscheduler.schedulers.blocking import BlockingScheduler

class Scheduler:
    def __init__(self, config: dict, run_fn):
        self.config = config
        self.run_fn = run_fn
        self.scheduler = BlockingScheduler()

    def _run_job(self) -> None:
        self.run_fn(self.config)

    # runs immediately on start, then repeats on the configured interval
    def start(self) -> None:
        self.scheduler.add_job(self._run_job, 'interval', hours=self.config['schedule_interval_hours'])
        self._run_job()
        self.scheduler.start()
