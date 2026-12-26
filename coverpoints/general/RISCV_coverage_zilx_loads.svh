// SPDX-License-Identifier: Apache-2.0

`ifdef ZILX_SUPPORTED
    wildcard bins lxh = {LXH};
    wildcard bins lxw = {LXW};
    wildcard bins lxhu = {LXHU};
    wildcard bins lxsb = {LXSB};
    wildcard bins lxsh = {LXSH};
    wildcard bins lxsw = {LXSW};
    wildcard bins lxsbu = {LXSBU};
    wildcard bins lxshu = {LXSHU};
    `ifdef UDB_MXLEN_64
        wildcard bins lxd = {LXD};
        wildcard bins lxwu = {LXWU};
        wildcard bins lxsd = {LXSD};
        wildcard bins lxswu = {LXSWU};
        wildcard bins lxsuwb = {LXSUWB};
        wildcard bins lxsuwh = {LXSUWH};
        wildcard bins lxsuww = {LXSUWW};
        wildcard bins lxsuwd = {LXSUWD};
        wildcard bins lxsuwbu = {LXSUWBU};
        wildcard bins lxsuwhu = {LXSUWHU};
        wildcard bins lxsuwwu = {LXSUWWU};
    `endif
`endif
