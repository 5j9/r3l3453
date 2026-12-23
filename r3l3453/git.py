from subprocess import check_call, check_output

from applog import logger


def check_git_status(ignore_git_status: bool) -> None:
    status = check_output(('git', 'status', '--porcelain'))
    if status:
        if ignore_git_status:
            logger.info(f'ignoring git status:\n{status.decode()}')
        else:
            raise SystemExit(
                'git status is not clean. Use --ignore-git-status to ignore this error.'
            )
    branch = (
        check_output(('git', 'branch', '--show-current')).rstrip().decode()
    )
    if branch not in ('master', 'main'):
        if ignore_git_status:
            logger.info(
                f'ignoring git branch ({branch} is not main or master).'
            )
        else:
            raise SystemExit(
                f'git is on {branch} branch (not main or master). '
                'Use --ignore-git-status to ignore this error.'
            )


def reset_and_delete_tag(release_version: str) -> None:
    logger.info('reset_and_delete_tag')
    check_call(['git', 'reset', '@^'])
    check_call(['git', 'tag', '--delete', f'v{release_version}'])


def commit(message: str, simulation: bool) -> None:
    args = ('git', 'commit', '--all', f'--message={message}')
    if simulation:
        logger.info(' '.join(args))
        return
    check_call(args)


def commit_and_tag(release_version: str, simulation: bool) -> None:
    commit(f'release: v{release_version}', simulation)
    git_tag = ('git', 'tag', '-a', f'v{release_version}', '-m', '')
    if simulation:
        logger.info(' '.join(git_tag))
        return
    check_call(git_tag)
