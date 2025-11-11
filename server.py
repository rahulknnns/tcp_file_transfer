import socket
import os
import struct
import threading

class FileServer:
    """
    A class-based TCP file server that handles persistent connections
    and multiple file operations (send/receive) per client.
    """
    
    BUFFER_SIZE = 65536  # 64KB

    def __init__(self, host='0.0.0.0', port=50000):
        self.host = host
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    def _handle_server_receive(self, conn, filesize, remote_path):
        """Server's logic to RECEIVE a file from the client (OpCode 1)."""
        try:
            # SECURITY: This is the dangerous part.
            dir_name = os.path.dirname(remote_path)
            if dir_name:
                os.makedirs(dir_name, exist_ok=True)
            
            # 1. Send "OK"
            conn.sendall(b'\x00') # 0x00 = OK
            
            # 2. Read file data
            print(f"[*] Receiving file: {remote_path} ({filesize} bytes)")
            bytes_received = 0
            with open(remote_path, 'wb') as f:
                while bytes_received < filesize:
                    bytes_to_read = min(self.BUFFER_SIZE, filesize - bytes_received)
                    data = conn.recv(bytes_to_read)
                    if not data:
                        print("[ERROR] Connection lost during file transfer.")
                        return
                    f.write(data)
                    bytes_received += len(data)

            if bytes_received == filesize:
                print(f"[SUCCESS] File received: {remote_path}")
            else:
                print(f"[FAILURE] Incomplete file: {remote_path}")
                
        except IOError as e:
            print(f"[ERROR] Could not write file: {e}")
        except Exception as e:
            print(f"[ERROR] Failed to receive file: {e}")
            try:
                conn.sendall(b'\x01') # 0x01 = Error
            except socket.error:
                pass # Client might be gone

    def _handle_server_send(self, conn, remote_path):
        """Server's logic to SEND a file to the client (OpCode 2)."""
        print(f"[*] Client requested file: {remote_path}")
        if not os.path.isfile(remote_path):
            print(f"[ERROR] File not found: {remote_path}")
            conn.sendall(b'\x01') # 1-byte "ERROR"
            conn.sendall(struct.pack('>L', 0)) # 4-byte filesize 0
            return

        try:
            # 1. Send "OK" status
            conn.sendall(b'\x00')
            
            # 2. Get and send 4-byte filesize
            filesize = os.path.getsize(remote_path)
            print(f"[*] Sending file: {remote_path} ({filesize} bytes)")
            conn.sendall(struct.pack('>L', filesize))
            
            # 3. Send file data
            with open(remote_path, 'rb') as f:
                while True:
                    data = f.read(self.BUFFER_SIZE)
                    if not data: break
                    conn.sendall(data)
            print(f"[SUCCESS] File sent: {remote_path}")
            
        except socket.error as e:
            print(f"[ERROR] Socket error while sending {remote_path}: {e}")
        except IOError as e:
            print(f"[ERROR] Could not read file {remote_path}: {e}")

    def _handle_client(self, conn, addr):
        """Handles a persistent client connection."""
        print(f"[+] Client connected: {addr}")
        
        try:
            while True:
                print(f"\n[*] Waiting for new request from {addr}...")
                
                # 1. Read 3-byte header payload length
                header_len_data = b""
                while len(header_len_data) < 3:
                    chunk = conn.recv(3 - len(header_len_data))
                    if not chunk: break
                    header_len_data += chunk
                
                if not header_len_data:
                    print(f"[-] Client {addr} disconnected.")
                    break
                
                payload_len = struct.unpack('>L', b'\x00' + header_len_data)[0]
                
                # 2. Read full header payload
                header_payload = b""
                while len(header_payload) < payload_len:
                    chunk = conn.recv(payload_len - len(header_payload))
                    if not chunk:
                        print("[ERROR] Connection lost while reading header.")
                        return
                    header_payload += chunk

                # 3. Parse header payload
                op_code = header_payload[0]
                filesize = struct.unpack('>L', header_payload[1:5])[0]
                remote_path = header_payload[5:].decode('utf-8')
                
                print(f"[!] Client requests op {op_code} for path: {remote_path}")
                
                if op_code == 1: # Client SEND
                    self._handle_server_receive(conn, filesize, remote_path)
                elif op_code == 2: # Client RECEIVE
                    self._handle_server_send(conn, remote_path)
                else:
                    print(f"[ERROR] Unknown operation code: {op_code}")
                    
        except socket.error as e:
            if "reset by peer" not in str(e):
                print(f"Socket error with {addr}: {e}")
        except Exception as e:
            print(f"An unexpected error occurred with {addr}: {e}")
        finally:
            conn.close()
            print(f"[-] Connection with {addr} closed.")

    def start(self):
        """Starts the server and listens for connections."""
        try:
            self.sock.bind((self.host, self.port))
            self.sock.listen()
            print(f"[*] Server listening on {self.host}:{self.port}")
            
            while True:
                conn, addr = self.sock.accept()
                # Use a thread for each client to handle multiple clients
                client_thread = threading.Thread(
                    target=self._handle_client, 
                    args=(conn, addr)
                )
                client_thread.daemon = True # Allows server to exit
                client_thread.start()
                
        except KeyboardInterrupt:
            print("\n[*] Server shutting down.")
        except socket.error as e:
            print(f"[FATAL] Server socket error: {e}")
        finally:
            self.sock.close()
            print("[-] Server socket closed.")

if __name__ == "__main__":
    server = FileServer()
    server.start()