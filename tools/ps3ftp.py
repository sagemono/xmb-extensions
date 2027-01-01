"""FTP to webMAN MOD.

webMAN needs a new socket for every file and, after about 90 of them in a row, stops answering for up to a minute. Link
then waits, connects again and repeats the step. An answer like "no such file" (ftplib.error_perm) is passed on at once.
"""
import ftplib
import io
import time


class Link:
    WAITS = (3, 10, 20, 30)  # seconds before each new try

    def __init__(self, host, timeout=15):
        self.host = host
        self.timeout = timeout
        self.connection = None  # made at the first step; open() makes it now and does not try again

    def open(self):
        self.close()
        connection = ftplib.FTP(self.host, timeout=self.timeout)
        connection.login()
        connection.voidcmd('TYPE I')
        self.connection = connection

    def close(self):
        connection, self.connection = self.connection, None
        if connection:
            try:
                connection.close()
            except OSError:
                pass

    def _run(self, step, was_done=None):
        """step(connection). was_done(): asked when a repeated step is refused. Was it finished before the connection broke?"""
        for tries, wait in enumerate((*self.WAITS, None)):
            try:
                if not self.connection:
                    self.open()
                return step(self.connection)
            except ftplib.error_perm:
                if tries and was_done and was_done():
                    return None
                raise
            except (OSError, EOFError, ftplib.Error):
                self.close()
                if wait is None:
                    raise
                if tries == 0:
                    print('The FTP server of the PS3 is not answering, trying again ...', flush=True)
                time.sleep(wait)

    def read(self, path):
        def step(connection):
            content = io.BytesIO()
            connection.retrbinary('RETR ' + path, content.write)
            return content.getvalue()
        return self._run(step)

    def write(self, path, data):
        self._run(lambda connection: connection.storbinary('STOR ' + path, io.BytesIO(data)))

    def list(self, path):
        """[(name, is a folder)]"""
        def step(connection):
            lines = []
            connection.retrlines('LIST ' + path, lines.append)
            return lines
        entries = [(line.split(None, 8)[-1], line[0] == 'd') for line in self._run(step)]
        return [(name, is_folder) for name, is_folder in entries if name not in ('.', '..')]

    def size(self, path):
        return self._run(lambda connection: connection.size(path))

    def stamp(self, path):
        """[size, time]: changes when the file does"""
        return self._run(lambda connection: [connection.size(path), connection.sendcmd('MDTM ' + path)])

    def exists(self, path):
        try:
            self.size(path)
            return True
        except ftplib.error_perm:
            return False

    def make_folder(self, path):
        self._run(lambda connection: connection.mkd(path))

    def remove_folder(self, path):
        """only works on empty folders"""
        self._run(lambda connection: connection.rmd(path))

    def delete(self, path):
        self._run(lambda connection: connection.delete(path), lambda: not self.exists(path))

    def rename(self, old, new):
        self._run(lambda connection: connection.rename(old, new), lambda: self.exists(new) and not self.exists(old))
