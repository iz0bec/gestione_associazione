<?php
/**
 * Progetto:    Gestione Associazione - connettore WordPress
 * Autore:      Bartolomeo Santoro aka IZ0BEC
 * Email:       info@iz0bec.info
 * Descrizione: Catalogo pubblico dei cimeli dal gestionale (ambito cimeli:lettura): elenco e scheda
 *              in cache, foto pubblicate copiate in wp-content/uploads/gestione-associazione/cimeli
 *              (il sito non chiede nulla al gestionale mentre un visitatore guarda la pagina).
 *              Shortcode [ga_cimeli categoria="…"] (elenco; con ?cimelio=… la scheda) e
 *              [ga_cimelio id="…"] (una scheda dentro una pagina).
 * Licenza:     CC0 1.0 Universal (pubblico dominio)
 * SPDX-License-Identifier: CC0-1.0
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

final class GA_Cimeli {

	const CACHE        = 'ga_cimeli';
	const FOTO_PER_GIRO = 40;   // foto nuove scaricate a ogni aggiornamento
	const ID_VALIDO    = '/^[bc]-[A-Za-z0-9_-]{1,64}$/';

	public static function avvia(): void {
		add_shortcode( 'ga_cimeli', array( __CLASS__, 'mostra_cimeli' ) );
		add_shortcode( 'ga_cimelio', array( __CLASS__, 'mostra_cimelio' ) );
	}

	public static function elenco(): array {
		$dati = get_option( self::CACHE, array() );
		return is_array( $dati['cimeli'] ?? null ) ? $dati['cimeli'] : array();
	}

	private static function cartella(): array {
		$up = wp_upload_dir( null, false );
		return array( trailingslashit( $up['basedir'] ) . 'gestione-associazione/cimeli/',
			trailingslashit( $up['baseurl'] ) . 'gestione-associazione/cimeli/' );
	}

	/** Legge il catalogo e copia le foto nuove; toglie le foto non più pubblicate. */
	public static function aggiorna(): int {
		if ( ! GA_Connettore::abbinato() ) {
			return 0;
		}
		try {
			$letti = GA_Connettore::leggi( '/cimeli' );
		} catch ( GA_Errore_Connettore $e ) {
			if ( 403 === $e->stato || 404 === $e->stato ) {  // ambito non abilitato o modulo spento
				update_option( self::CACHE, array( 'cimeli' => array(), 'letto_il' => time() ), false );
				self::pulisci( array() );
				return 0;
			}
			throw $e;
		}
		$cimeli = array();
		$campi  = array_flip( array( 'id', 'numero', 'nome', 'categoria', 'datazione', 'autore', 'appartenuto_a',
			'materiali', 'dimensioni', 'descrizione', 'foto' ) );
		foreach ( is_array( $letti ) ? $letti : array() as $c ) {
			$c         = array_intersect_key( (array) $c, $campi );
			$c['foto'] = array_values( array_filter( (array) ( $c['foto'] ?? array() ),
				fn( $f ) => is_array( $f ) && preg_match( self::ID_VALIDO, (string) ( $f['id'] ?? '' ) ) ) );
			$cimeli[]  = $c;
		}
		list( $dir ) = self::cartella();
		wp_mkdir_p( $dir );
		$usate = array();
		$nuove = 0;
		foreach ( $cimeli as $c ) {
			foreach ( $c['foto'] as $f ) {
				$usate[ $f['id'] ] = true;
				$file              = $dir . $f['id'] . '.jpg';
				if ( file_exists( $file ) || $nuove >= self::FOTO_PER_GIRO ) {
					continue;
				}
				$nuove++;
				try {
					$foto = GA_Connettore::leggi( '/cimeli/foto/' . rawurlencode( $f['id'] ) );
				} catch ( GA_Errore_Connettore $e ) {
					continue;  // tolta nel frattempo: al prossimo giro sparisce dal catalogo
				}
				$jpeg = base64_decode( (string) ( $foto['dati'] ?? '' ), true );
				if ( false !== $jpeg && "\xFF\xD8" === substr( $jpeg, 0, 2 ) ) {
					file_put_contents( $file, $jpeg );
				}
			}
		}
		update_option( self::CACHE, array( 'cimeli' => $cimeli, 'letto_il' => time() ), false );
		self::pulisci( $usate );
		return count( $cimeli );
	}

	private static function pulisci( array $usate ): void {
		list( $dir ) = self::cartella();
		foreach ( glob( $dir . '*.jpg' ) ?: array() as $file ) {
			if ( empty( $usate[ basename( $file, '.jpg' ) ] ) ) {
				wp_delete_file( $file );
			}
		}
	}

	private static function url_foto( string $id ): string {
		list( $dir, $url ) = self::cartella();
		return file_exists( $dir . $id . '.jpg' ) ? $url . rawurlencode( $id ) . '.jpg' : '';
	}

	private static function prima_foto( array $c ): string {
		foreach ( $c['foto'] ?? array() as $f ) {
			$u = self::url_foto( $f['id'] );
			if ( '' !== $u ) {
				return $u;
			}
		}
		return '';
	}

	public static function mostra_cimeli( $attributi = array() ): string {
		$a = shortcode_atts( array( 'categoria' => '' ), $attributi );
		wp_enqueue_style( 'gestione-associazione' );
		$scelto = isset( $_GET['cimelio'] ) ? sanitize_text_field( wp_unslash( $_GET['cimelio'] ) ) : '';  // phpcs:ignore WordPress.Security.NonceVerification
		if ( '' !== $scelto ) {
			$scheda = self::scheda( $scelto, true );
			if ( '' !== $scheda ) {
				return $scheda;
			}
		}
		$h        = '';
		$corrente = null;
		foreach ( self::elenco() as $c ) {
			if ( '' !== $a['categoria'] && 0 !== strcasecmp( $a['categoria'], (string) $c['categoria'] ) ) {
				continue;
			}
			if ( $corrente !== $c['categoria'] ) {
				$h       .= ( null === $corrente ? '' : '</div>' ) . '<h3 class="ga-cimeli-categoria">' . esc_html( $c['categoria'] ) . '</h3><div class="ga-cimeli-griglia">';
				$corrente = $c['categoria'];
			}
			$foto = self::prima_foto( $c );
			$link = esc_url( add_query_arg( 'cimelio', rawurlencode( $c['id'] ) ) );
			$h   .= '<a class="ga-cimelio-scheda" href="' . $link . '">'
				. ( '' !== $foto ? '<img src="' . esc_url( $foto ) . '" alt="' . esc_attr( $c['nome'] ) . '" loading="lazy">' : '' )
				. '<span class="ga-cimelio-nome">' . esc_html( $c['nome'] ) . '</span>'
				. ( '' !== (string) $c['datazione'] ? '<span class="ga-cimelio-data">' . esc_html( $c['datazione'] ) . '</span>' : '' )
				. '</a>';
		}
		if ( '' === $h ) {
			return '<p class="ga-vuoto">' . esc_html__( 'Nessun cimelio nel catalogo.', 'gestione-associazione' ) . '</p>';
		}
		return '<div class="ga-cimeli">' . $h . '</div></div>';
	}

	public static function mostra_cimelio( $attributi = array() ): string {
		$a = shortcode_atts( array( 'id' => '' ), $attributi );
		wp_enqueue_style( 'gestione-associazione' );
		$h = self::scheda( (string) $a['id'], false );
		return '' !== $h ? $h : '<p class="ga-vuoto">' . esc_html__( 'Cimelio non disponibile.', 'gestione-associazione' ) . '</p>';
	}

	private static function scheda( string $id, bool $con_ritorno ): string {
		foreach ( self::elenco() as $c ) {
			if ( (string) $c['id'] !== $id ) {
				continue;
			}
			$righe = array(
				__( 'Categoria', 'gestione-associazione' )            => $c['categoria'] ?? '',
				__( 'Datazione', 'gestione-associazione' )            => $c['datazione'] ?? '',
				__( 'Autore o manifattura', 'gestione-associazione' ) => $c['autore'] ?? '',
				__( 'Appartenuto a', 'gestione-associazione' )        => $c['appartenuto_a'] ?? '',
				__( 'Materiali', 'gestione-associazione' )            => $c['materiali'] ?? '',
				__( 'Dimensioni', 'gestione-associazione' )           => $c['dimensioni'] ?? '',
				__( 'Inventario n.', 'gestione-associazione' )        => (string) ( $c['numero'] ?? '' ),
			);
			$h = '<article class="ga-cimelio"><h2>' . esc_html( $c['nome'] ) . '</h2><dl>';
			foreach ( $righe as $etichetta => $valore ) {
				if ( '' !== (string) $valore ) {
					$h .= '<dt>' . esc_html( $etichetta ) . '</dt><dd>' . esc_html( $valore ) . '</dd>';
				}
			}
			$h .= '</dl>';
			if ( '' !== (string) ( $c['descrizione'] ?? '' ) ) {
				$h .= wpautop( esc_html( $c['descrizione'] ) );
			}
			$foto = '';
			foreach ( $c['foto'] ?? array() as $f ) {
				$u = self::url_foto( $f['id'] );
				if ( '' !== $u ) {
					$didascalia = (string) ( $f['didascalia'] ?? '' );
					$foto      .= '<figure><a href="' . esc_url( $u ) . '"><img src="' . esc_url( $u ) . '" alt="' . esc_attr( '' !== $didascalia ? $didascalia : $c['nome'] ) . '" loading="lazy"></a>'
						. ( '' !== $didascalia ? '<figcaption>' . esc_html( $didascalia ) . '</figcaption>' : '' ) . '</figure>';
				}
			}
			if ( '' !== $foto ) {
				$h .= '<div class="ga-cimelio-foto">' . $foto . '</div>';
			}
			if ( $con_ritorno ) {
				$h .= '<p><a href="' . esc_url( remove_query_arg( 'cimelio' ) ) . '">' . esc_html__( '← Tutti i cimeli', 'gestione-associazione' ) . '</a></p>';
			}
			return $h . '</article>';
		}
		return '';
	}
}
