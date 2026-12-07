# SSH access to the Pi

Use a dedicated key for the regular Pi account. The private key stays on the Mac; only its `.pub` line is installed on the Pi.

## 1. Create a key on the Mac

In the Mac's Terminal app, create a passphrase-protected Ed25519 key. `ssh-keygen` will ask for a passphrase; do not share it.

```sh
mkdir -p ~/.ssh
chmod 700 ~/.ssh
ssh-keygen -t ed25519 -a 64 -C "pi-admin" -f ~/.ssh/id_ed25519_pi
```

If the key file already exists, stop and use that key or choose another filename. Do not overwrite it. Copy the public key to the clipboard:

```sh
pbcopy < ~/.ssh/id_ed25519_pi.pub
```

## 2. Add the public key through Raspberry Pi Connect

Open a terminal session on the Pi and confirm `id -un` prints the intended regular username. Run these commands as that user, without `sudo`:

```sh
umask 077
install -d -m 700 "$HOME/.ssh"
printf 'Paste the single public key line, then press Enter: '
IFS= read -r pubkey
printf '%s\n' "$pubkey" >> "$HOME/.ssh/authorized_keys"
chmod 700 "$HOME/.ssh"
chmod 600 "$HOME/.ssh/authorized_keys"
unset pubkey
```

This appends the key without replacing any existing authorized keys.

## 3. Verify and pin the Pi host key

In Raspberry Pi Connect, read the Pi's ED25519 SSH host-key fingerprint:

```sh
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

On the Mac, fetch the public host key and compare its fingerprint with the value read through Connect:

```sh
ssh-keyscan -t ed25519 <PI_ADDRESS> > /tmp/pi_ssh_hostkey
ssh-keygen -lf /tmp/pi_ssh_hostkey
```

Only if they match, append it to the Mac's known-hosts file:

```sh
cat /tmp/pi_ssh_hostkey >> ~/.ssh/known_hosts
chmod 600 ~/.ssh/known_hosts
rm /tmp/pi_ssh_hostkey
```

Never accept a host key that does not match the independently verified fingerprint.

## 4. Configure and test the SSH alias

Add a stanza to `~/.ssh/config` on the Mac, replacing the placeholders with values from local operator notes:

```sshconfig
Host pi-server
    HostName <PI_ADDRESS_OR_NAME>
    User <PI_USERNAME>
    IdentityFile ~/.ssh/id_ed25519_pi
    IdentitiesOnly yes
    AddKeysToAgent yes
    UseKeychain yes
```

Then connect with:

```sh
ssh pi-server
```

On macOS, `ssh-add --apple-use-keychain ~/.ssh/id_ed25519_pi` can store the passphrase in the login Keychain.
