"""Retry infrastructure preemption only, independently of semantic evaluation."""
def preempted(error):
    name=type(error).__name__
    message=str(error).lower()
    return name in {'ExecutionError','InputCancellation','RemoteError'} and any(marker in message for marker in ('preempt','worker shutdown','container terminated','container was terminated','input was cancelled','input canceled'))


def retry_preemptions(call,payload,events):
    for attempt in range(3):
        try:return call(payload)
        except Exception as error:
            if not preempted(error) or attempt==2:raise
            events.append(dict(attempt=attempt+1,error=repr(error)))
