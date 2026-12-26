# Security

Please report a security problem privately through "Report a vulnerability" on the Security tab of the GitHub
repository, not in a public issue. These count as one: text of one recipient that reaches another, a learned rule that is
used without a person's approval, and text that is still in the store after `forget()`.

`ownersedit` opens no network connection and runs nothing but the functions you hand to it. `SQLiteStore` writes the one
file you name, unencrypted. Your model function sees the texts and decides where they go.
